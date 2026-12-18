"""Optional Colab recorder. No API calls, model imports or changes to running jobs."""
import base64
import csv
from datetime import datetime, timezone
import html
import re
import threading
import time
from pathlib import Path


def fields(path, names):
    try:
        with open(path, encoding='ascii', errors='replace') as f:
            return {s[0]: int(s[1]) for line in f if len(s := line.split()) > 1 and s[0] in names}
    except (OSError, ValueError):
        return {}


def memory(pid):
    m = fields('/proc/meminfo', {'MemTotal:', 'MemAvailable:'})
    p = fields(f'/proc/{pid}/status', {'VmRSS:', 'VmHWM:', 'RssAnon:', 'RssFile:'}) if pid else {}
    def mib(k):
        return round(k / 1024, 1) if k is not None else None
    free = m.get('MemAvailable:')
    used = m['MemTotal:'] - free if free is not None and 'MemTotal:' in m else None
    return dict(ram_MiB=mib(used), available_MiB=mib(free), rss_MiB=mib(p.get('VmRSS:')),
                hwm_MiB=mib(p.get('VmHWM:')), anon_MiB=mib(p.get('RssAnon:')),
                file_MiB=mib(p.get('RssFile:')), oom_kill=fields('/proc/vmstat', {'oom_kill'}).get('oom_kill'))


def token(value):
    # Only short technical identifiers, never paths, filenames, logs or prompts.
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_+.-]{1,40}', value) else ''


class Recorder:
    interval = 0.05
    max_seconds = 6 * 3600
    columns = ('utc sec stage job cut task phase step mode engine method restart_reason retry_reason '
               'pid exit ram_MiB available_MiB rss_MiB hwm_MiB anon_MiB file_MiB gpu_MiB oom_kill events free_sec').split()

    def __init__(self, app, folder):
        self.app, self.folder = app, folder
        self.stop = threading.Event()
        self.worker = None
        self.path = None
        self.status = {}
        self.error = ''
        self.guard = threading.Lock()

    def start(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        name = datetime.now(timezone.utc).strftime('MV-Clip-Trace-%Y%m%d-%H%M%S-%f.csv')
        self.path = self.folder / name
        self.status, self.error = {}, ''
        self.origin = time.monotonic()
        self.last_free = getattr(self.app, 'last_free_request', None)
        self.stop.clear()
        self.worker = threading.Thread(target=self.run, daemon=True, name='mv-clip-trace')
        self.worker.start()

    def run(self):
        nv = gpu = None
        try:
            try:
                import pynvml
                pynvml.nvmlInit()
                nv = pynvml
                gpu = nv.nvmlDeviceGetHandleByIndex(0)
            except Exception:
                pass  # Don't launch nvidia-smi twenty times a second.
            with self.path.open('x', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, self.columns)
                writer.writeheader()
                self.record(writer, f, nv, gpu)
        except Exception as e:
            self.error = type(e).__name__
        finally:
            if nv is not None:
                try:
                    nv.nvmlShutdown()
                except Exception:
                    pass

    def record(self, writer, f, nv, gpu):
        a = self.app
        prev, context, peaks = {}, {}, {}
        job = samples = 0
        first_oom = last_job = None
        flush_at = 0
        while True:
            now = time.monotonic()
            sec = round(now - self.origin, 3)
            events = []
            st = a.state.copy()
            busy = st.get('busy', False)
            if busy:
                task = token(st.get('operation'))
                w = st.get('workspace_job') or {} if task in ('generate', 'repair') else {}
                cut = w.get('cut') or ''
                if task == 'upscale':
                    cut = (st.get('upscale_name') or '').split('_', 1)[0]
                cut = cut if re.fullmatch(r'[A-Za-z]{1,6}\d{1,8}', cut) else ''
                key = (st.get('started'), task, cut)
                if key != last_job:
                    job += 1
                    events.append('begin')
                    last_job = key
                plan = st.get('frame_plan') or {} if task == 'generate' else {}
                context = dict(task=task, cut=cut, job=job, mode=token(w.get('mode')),
                               engine=token(w.get('engine')), method=token(w.get('method')),
                               restart_reason=token(plan.get('restart_reason')), retry_reason=token(plan.get('retry_reason')))
            elif last_job is not None:
                events.append('end')
                last_job = None
            proc = a.process
            pid, rc = (proc.pid, proc.poll()) if proc is not None else (None, None)
            row = dict(context, utc=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                       sec=sec, stage='active' if busy else ('after' if job else 'idle'),
                       phase=token(st.get('phase')), step=token(getattr(a.recorder, 'current', None)) if busy else '',
                       pid=pid, exit=rc, gpu_MiB=None, **memory(pid if rc is None else None))
            if gpu is not None:
                try:
                    row['gpu_MiB'] = round(nv.nvmlDeviceGetMemoryInfo(gpu).used / 2**20, 1)
                except Exception:
                    pass
            free = getattr(a, 'last_free_request', None)
            if free is not None and free != self.last_free:
                row['free_sec'] = round(free - self.origin, 3)
                events.append('free_request')
                self.last_free = free
            if prev and pid != prev['pid']:
                events.append('pid_change')
            if rc is not None and (rc != prev.get('exit') or pid != prev.get('pid')):
                events.append('exit')
            oom = row['oom_kill']
            if oom is not None:
                if first_oom is None:
                    first_oom = oom
                if prev.get('oom_kill') not in (None, oom):
                    events.append('oom_change')
            if self.stop.is_set() or sec >= self.max_seconds:
                events.append('stop' if self.stop.is_set() else 'limit')
            row['events'] = '|'.join(events)
            writer.writerow(row)
            if now >= flush_at or events:
                f.flush()
                flush_at = now + 1
            samples += 1
            for k in ('ram_MiB','gpu_MiB','rss_MiB'):
                if row[k] is not None:
                    peaks[k] = max(peaks.get(k, 0), row[k])
            self.status = dict(row, peaks=peaks.copy(), samples=samples,
                               oom_delta=oom-first_oom if oom is not None else None)
            prev = row
            if 'stop' in events or 'limit' in events:
                return
            self.stop.wait(max(0.005, self.interval - (time.monotonic() - now)))

    def request(self, action, name='', offset=0):
        with self.guard:
            running = self.worker and self.worker.is_alive()
            if action == 'start' and not running:
                self.start()
            elif action == 'stop' and running:
                self.stop.set()
                self.worker.join(timeout=1)
            elif action in ('csv', 'html'):
                if running or not self.path or not self.path.is_file():
                    raise ValueError('not ready')
                path = self.path.with_suffix('.' + action)
                if not offset and action == 'html':
                    report(self.path, path, self.status)
                if offset and name != path.name:
                    raise ValueError('recording changed')
                with path.open('rb') as f:
                    f.seek(offset)
                    data = f.read(384 * 1024)
                    return dict(name=path.name, data=base64.b64encode(data).decode('ascii'),
                                offset=f.tell(), size=path.stat().st_size)
            return dict(running=bool(self.worker and self.worker.is_alive()), error=self.error,
                        ready=bool(self.status and self.path.is_file()), sample=self.status)


def report(source, target, status):
    # Stream the CSV into fixed-width peak bins, not one HTML point per sample.
    width = 960
    span = max(1, status.get('sec', 0))
    series = {'ram_MiB': '#6fe4c1', 'gpu_MiB': '#f8b65b', 'rss_MiB': '#84adff'}
    bins = {k: [None] * width for k in series}
    jobs, marks = {}, []
    with source.open(encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            if r.get('events') is None:
                continue
            sec = float(r['sec'])
            i = min(width-1, int(sec / span * width))
            for k, points in bins.items():
                if r[k]:
                    points[i] = max(points[i] or 0, float(r[k])/1024)
            if r['job']:
                j = jobs.setdefault(r['job'], dict(start=sec, end=sec, active=None, after=None, gpu=None,
                                                  cut=r['cut'], task=r['task'], config='', reason='', result=''))
                if r['stage'] == 'active':
                    j['end'] = sec
                    j['config'] = ' / '.join(filter(None, (r['mode'], r['engine'], r['method'])))
                    j['reason'] = ' / '.join(v for v in (r['restart_reason'], r['retry_reason']) if v and v!='none')
                    if r['gpu_MiB']:
                        j['gpu'] = max(j['gpu'] or 0, float(r['gpu_MiB']))
                elif not j['result']:
                    j['result'] = r['phase']
                if r['ram_MiB']:
                    stage = r['stage']
                    j[stage] = max(j[stage] or 0, float(r['ram_MiB']))
            for event in r['events'].split('|'):
                if event in ('free_request','pid_change','exit','oom_change','limit'):
                    marks.append((r['free_sec'] if event=='free_request' else r['sec'], r['cut'], event,
                                  r['pid'], r['exit'], r['oom_kill']))
    top = max(4, int(max((v for pts in bins.values() for v in pts if v is not None), default=0)/4+1)*4)
    svg = ['<svg viewBox="-45 -18 1040 302" role="img" aria-label="RAM, GPU and ComfyUI RSS in GiB">']
    for n in range(5):
        y = 240 - n*60
        svg.append(f'<path stroke="#35455b" d="M0 {y}H960"/><text x="-10" y="{y+5}" text-anchor="end">{n*top//4}</text>'
                   f'<text x="{n*240}" y="267" text-anchor="middle">{n*span/4:.0f}s</text>')
    for t, _, event, *_ in marks:
        x = float(t)*width/span
        color = '#ff827e' if event in ('oom_change','exit') else '#93a5c1'
        svg.append(f'<path stroke="{color}" stroke-dasharray="4 4" d="M{x:.1f} 0V240"><title>{t}s {event}</title></path>')
    for k, points in bins.items():
        coords = ' '.join(f'{i},{240-v*240/top:.2f}' for i,v in enumerate(points) if v is not None)
        if coords:
            svg.append(f'<polyline fill="none" stroke="{series[k]}" stroke-width="2" points="{coords}"/>')
    svg.append('</svg>')
    def gib(v):
        return '—' if v is None else f'{v/1024:.2f}'
    def row(values):
        return '<tr>' + ''.join('<td>'+html.escape(str(v))+'</td>' for v in values) + '</tr>'
    def table(head, rows):
        return '<div><table><thead>'+row(head.split('|'))+'</thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    summary = table('開始 s|Cut|処理 / Task|設定 / Setup|秒 / s|RAM|処理後 / After|GPU|再起動・再試行 / Restart or retry|状態 / State',
                    (row((round(j['start'], 1), j['cut'], j['task'], j['config'], round(j['end']-j['start'], 1),
                          gib(j['active']), gib(j['after']), gib(j['gpu']), j['reason'], j['result'] or '—')) for j in jobs.values()))
    events = table('秒 / s|Cut|イベント / Event|PID|終了コード / Exit|OS oom_kill',
                   (row(m) for m in marks)) if marks else 'なし / None'
    peaks = status.get('peaks', {})
    legend = '　'.join(f'<b style="color:{series[k]}">{label} {gib(peaks.get(k))}</b>'
                      for k,label in zip(series, ('RAM','GPU','ComfyUI RSS')))
    delta = status.get('oom_delta')
    target.write_text(f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>MV Clip · Memory trace</title><style>
body{{color:#e3ecfa;background:#101722;font:14px/1.55 system-ui;margin:3% auto;padding:0 3%;max-width:1120px}}
h1{{font-size:22px}}h2{{font-size:17px;margin-top:28px}}p,text{{color:#abbcd3;fill:#abbcd3}}
div{{overflow:auto}}table{{border-collapse:collapse;width:100%;white-space:nowrap}}td{{padding:7px 10px;border-bottom:1px solid #304053}}
thead{{background:#202d40;color:#bcd0ef}}svg{{width:100%;margin-top:12px}}
</style><h1>MV Clip · 精密計測 / Memory trace</h1>
<p>{html.escape(source.stem)} · {status.get('samples',0)} samples · {status.get('sec',0):.1f} s · OS oom_kill Δ {delta if delta is not None else '—'}</p>
<h2>観測最大値 / Observed peaks · GiB</h2>{legend}{''.join(svg)}
<p>時間帯ごとの最大値。破線は下記のイベントです。RSSはRAMの内数で、合算しません。<br>
Peak per time bin. Dashed lines mark events below. RSS overlaps system RAM.</p>
<h2>処理別 / Operations · GiB</h2>{summary}
<p>「処理後」は次の処理開始または計測終了までのRAM最大値です。— は未取得。<br>
After = peak RAM until the next job or the end of recording. — = unavailable.</p>
<h2>イベント / Events</h2>{events}
<p>free_request は解放要求時刻です。oom_kill はOS全体の累計で、対象プロセスを特定できません。<br>
free_request marks the request. System-wide OOM counts do not identify the affected process.</p>''', encoding='utf-8')


def panel(app, template, version):
    if app is None:
        print('先に①を実行してください / Run ① first')
        return
    from google.colab import output
    from IPython.display import HTML, JSON, display
    if not hasattr(app, '_precision_probe'):
        app._precision_probe = Recorder(app, Path('/content/mv-clip-traces'))
    probe = app._precision_probe
    def callback(*args):
        try:
            return JSON(probe.request(*args))
        except Exception as e:
            return JSON(dict(failure=type(e).__name__))
    output.register_callback('mv_clip.precision', callback)
    markup, script = template.replace('__VERSION__', version).split('<script>')
    display(HTML(markup))
    output.eval_js(script.split('</script>')[0], ignore_result=True)
