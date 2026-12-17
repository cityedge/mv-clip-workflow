"""A single bounded Colab output, painted on the kernel thread only."""
import json
from pathlib import Path
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait

LABELS = {
    'transformer': 'Transformer', 'projection': 'Projection', 'text': 'Text encoder',
    'audio_vae': 'Audio VAE', 'video_vae': 'Video VAE', 'upscaler': 'Upscaler',
}


def duration(value):
    m, s = divmod(max(0, int(value)), 60)
    return f'{m}:{s:02d}'


def role(spec):
    name = spec['role']
    if name.startswith('Repair '):
        return 'Qwen · ' + {'diffusion_models':'Transformer', 'text_encoders':'Text encoder', 'vae':'VAE'}[spec['folder']]
    tag, _, part = name.partition(' ')
    if tag in ('LTX25','LTX23'):
        return 'LTX 2.' + tag[-1] + ' · ' + LABELS.get(part, part)
    return name


class Panel:
    def __init__(self, language, selection, specs, fast, callback):
        self.language, self.callback = language, callback
        self.mounted = False
        template = Path(__file__).with_name('select_panel.html').read_text(encoding='utf-8')
        self.markup, script = template.split('<script>')
        self.controller = script.split('</script>')[0].strip()
        self.selection = selection
        self.specs = specs
        self.fast = fast
        self.started = self.changed = self.last_byte = time.monotonic()
        self.lock = threading.RLock()
        self.machine = self.warning = self.failure = self.omitted = ''
        self.environment = ('Drive に接続', 'Connecting Drive')
        self.activity = ''
        self.total = sum(s['bytes'] for s in specs)
        self.done = self.reused = self.bytes = self.count = 0
        self.current = None
        self.finished = False
        self.history = []

    def log(self, message):
        with self.lock:
            self.history.append((duration(time.monotonic()-self.started), message))
            del self.history[:-64]

    def phase(self, message):
        with self.lock:
            pieces = message.split(' / ', 1)
            self.environment = (pieces[0], pieces[-1])
            self.changed = time.monotonic()
            self.log(self.environment)

    def warn(self, message):
        with self.lock:
            self.warning = message
            self.log(message)

    def begin(self, spec):
        with self.lock:
            self.activity = ''
            self.current = spec
            self.bytes = 0
            self.file_start = self.last_byte = time.monotonic()

    def progress(self, value):
        with self.lock:
            self.bytes = value
            self.last_byte = time.monotonic()

    def complete(self, spec, reused=False):
        with self.lock:
            self.done += spec['bytes']
            self.count += 1
            if reused:
                self.reused += spec['bytes']
            self.current = None
            self.bytes = 0
            if reused:
                self.log('↻ '+spec['name'])
            if self.count==len(self.specs):
                self.activity = ('転送完了', 'Transfer complete')

    def _render(self, now, english):
        def t(ja, en):
            return en if english else ja
        def local(value):
            return t(*value) if isinstance(value, tuple) else value
        elapsed = duration(now-self.started)
        amount = min(self.total, self.done+self.bytes)
        final = self.finished or bool(self.failure)
        state = (t('起動できませんでした','Setup failed') if self.failure else
                 t('準備完了 · ②を実行してください','Ready · Run ②') if self.finished else
                 t('起動中','Starting'))
        stage_time = '' if final else duration(now-self.changed)
        if self.failure:
            line = t('停止', 'Stopped')
            sub = role(self.current) if self.current else ''
        elif self.finished:
            cached = f'{self.done/1e9:.2f} GB'
            direct = f'{(self.total-self.done)/1e9:.2f} GB'
            line = t('一時ディスク ', 'Local ') + cached + '  ·  Drive ' + direct
            sub = t('モデルは初回の生成時にメモリに読み込みます。','Weights enter memory on first generation.')
        elif not self.fast or self.warning:
            line = t('Drive 直接参照', 'Direct from Drive')
            sub = local(self.activity)
        else:
            line = f'{amount/1e9:.2f} / {self.total/1e9:.2f} GB  ·  {int(100*amount/self.total)}%'
            sub = local(self.activity) or t('転送を準備中', 'Preparing transfer')
            if self.current:
                pct = int(100*self.bytes/self.current['bytes'])
                age = int(now-self.last_byte)
                more = (t('検証中','Verifying') if pct==100 else
                        t(f'受信待ち {age}秒',f'Waiting {age}s') if age>=15 else '')
                sub = f"{self.count+1}/{len(self.specs)}　{role(self.current)}  ·  {pct}%  ·  {duration(now-self.file_start)}　{more}"
        recycled = (t('再利用 ', 'Reused ')+f'{self.reused/1e9:.2f} GB') if self.reused else ''
        history = '\n'.join(f'{stamp:>6}  {local(msg)}' for stamp, msg in self.history) if final else ''
        return dict(state=state, elapsed=t('経過 ', 'Elapsed ')+elapsed,
                    selection=local(self.selection), machine=self.machine,
                    environment=t('実行環境　','Environment　')+local(self.environment), stage=stage_time,
                    transfer=t('モデル転送','Model transfer'), amount=line, activity=sub, reused=recycled,
                    note='\n'.join(local(v) for v in (self.omitted, self.failure or self.warning) if v),
                    summary=t('起動ログ','Setup log'), history=history)

    def render(self):
        with self.lock:
            now = time.monotonic()
            final = self.finished or bool(self.failure)
            amount = self.done if final or self.warning else min(self.total, self.done+self.bytes)
            return dict(ja=self._render(now, False), en=self._render(now, True),
                        fast=self.fast, failed=bool(self.failure), final=final,
                        percent=round(100*amount/self.total, 2) if self.total else 0)

    def script(self, frame, bootstrap=False):
        def js(value):
            return json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')
        if not bootstrap:
            return 'document.getElementById("mv11-loader")?.updateLoader?.('+js(frame)+')'
        # Drive authorization can clear cell output. Restore the shell only if
        # missing, never replace an active panel or interrupt its open dropdown.
        return f"""(() => {{
  let panel = document.getElementById('mv11-loader');
  if (!panel) {{
    document.body.insertAdjacentHTML('beforeend', {js(self.markup)});
    panel = document.getElementById('mv11-loader');
  }}
  if (!panel.updateLoader) ({self.controller})(panel, {js(self.language)}, {js(self.callback)});
  panel.updateLoader({js(frame)});
}})()"""

    def show(self, *, bootstrap=True):
        from google.colab import output
        from IPython.display import HTML, clear_output, display
        if not self.mounted:
            clear_output(wait=True)
            display(HTML(self.markup))
            self.mounted = True
            bootstrap = True
        output.eval_js(self.script(self.render(), bootstrap), ignore_result=True)

    def monitor(self, task, stop):
        # Mount and interactive OAuth have already returned on the main thread.
        # Never stream output from the installer, transfer or range workers.
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(task)
            first = True
            try:
                while not job.done():
                    self.show(bootstrap=first)
                    first = False
                    wait([job], timeout=1.5)
                return job.result()
            finally:
                stop.set()
