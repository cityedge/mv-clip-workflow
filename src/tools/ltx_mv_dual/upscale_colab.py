"""Standalone MV Clip 12 runtime. Local imports are inlined by build_upscale.py."""
import csv
from datetime import datetime, timezone, timedelta
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import statistics
import subprocess as sp
import tempfile
import time
import urllib.request
import uuid

import ipywidgets as widgets
import psutil
import torch
import torch.nn.functional as F
from IPython.display import display, Video
from upscale_models import Scaler, WEIGHTS
from upscale_trial import probe, process


def tr(ja, en):
    return en if LANGUAGE == 'English' else ja


# Values are model scale and final landscape dimensions. x2 keeps the full frame.
MODES = {'FHD_x4': (4,1920,1080), 'WQHD_x4': (4,2560,1440),
         'x2': (2,None,None), 'FHD_x2': (2,1920,1080)}
MODEL_KEYS = {4:'efrlfn4', 2:'efrlfn'}


def mode_label(mode):
    return {
        'FHD_x4': tr('フルHD　1920×1080　標準（4倍モデル）','Full HD  1920×1080  Default (4× model)'),
        'WQHD_x4': tr('WQHD　2560×1440（4倍モデル）','WQHD  2560×1440  (4× model)'),
        'x2': tr('元解像度の2倍　切り取りなし（2倍モデル）','Native 2×  Full frame (2× model)'),
        'FHD_x2': tr('フルHD　1920×1080　比較用（2倍モデル）','Full HD  1920×1080  Comparison (2× model)'),
    }[mode]


def framing(mode, width, height):
    """Return the centered source rectangle and the exact output raster."""
    _, ow, oh = MODES[mode]
    if mode == 'x2':
        return 0, 0, width, height, width*2, height*2
    if width == height:
        # Match the pixel count of the 16:9 target (16 × 9 = 12 × 12).
        side = ow * 3 // 4
        return 0, 0, width, height, side, side
    a, b = 16, 9
    if width < height:
        ow, oh = oh, ow
        a, b = b, a
    units = min(width//a, height//b)
    if not units:
        raise ValueError('Input too small for a 16:9 crop')
    cw, ch = a*units, b*units
    return (width-cw)//2, (height-ch)//2, cw, ch, ow, oh


def resize_output(model, mode, rect):
    if model.scale != MODES[mode][0]:
        raise ValueError('Unexpected EfRLFN model scale')
    if mode == 'x2':
        return model
    left, top, cw, ch, ow, oh = rect
    k = model.scale
    def resize(y):
        # Use the entire input for inference. Crop only after reconstruction.
        crop = y[:, :, top*k:(top+ch)*k, left*k:(left+cw)*k]
        return F.interpolate(crop.clamp_(0,1).float(), size=(oh,ow),
                             mode='bicubic', align_corners=False, antialias=True)
    def render(raw, w, h):
        return model(raw, w, h, postprocess=resize)
    return render


def prepare_weights(root, cache, scale):
    name, expected, link = WEIGHTS[MODEL_KEYS[scale]]
    size = {2:1968047, 4:2035631}[scale]
    target = cache / name
    manual = root / 'models' / 'upscale_models' / name
    cache.mkdir(exist_ok=True, parents=True)
    for candidate in (target, manual):
        if candidate.is_file() and candidate.stat().st_size == size:
            data = candidate.read_bytes()
            if hashlib.sha256(data).hexdigest() == expected:
                if candidate != target:
                    target.write_bytes(data)
                return
    file_id = link.split('/d/')[1].split('/')[0]
    url = f'https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t'
    print(tr(f'EfRLFN ×{scale} を取得中', f'Downloading EfRLFN ×{scale}'))
    try:
        with urllib.request.urlopen(url, timeout=60) as req:
            data = req.read(size+1)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError('SHA-256 mismatch')
        target.write_bytes(data)
    except (OSError, ValueError) as exc:
        raise RuntimeError(tr(
            f'自動取得できません。{link} から取得し {manual} に置いて①を再実行してください。',
            f'Download from {link}, save as {manual} and rerun ①.')) from exc


def renders(folder):
    return sorted((p for p in (folder/'renders').iterdir()
                   if p.suffix.casefold() == '.mp4' and p.is_file() and not p.is_symlink()),
                  key=lambda p: p.name.casefold())


def latest(folder, files):
    """Use the #11 take convention. Skip ambiguous or unrelated names."""
    plan = json.loads((folder/'project.json').read_text(encoding='utf-8-sig'))
    aliases = {}
    order = []
    for cut in plan['cuts']:
        key = cut['id']
        order.append(key)
        tag = key if len(key) <= 24 else key[:15] + '_' + hashlib.sha256(key.encode()).hexdigest()[:8]
        for prefix in (tag, key[:24]):
            aliases.setdefault(prefix.casefold(), set()).add(key)
    selected = {}
    for path in files:
        m = re.fullmatch(r'(.{1,24}?)_T([0-9]+)_(.+)\.mp4', path.name, re.I)
        ids = aliases.get(m[1].casefold(), set()) if m else set()
        if len(ids) == 1:
            key, = ids
            rank = (int(m[2]), path.stat().st_mtime_ns, path.name)
            if key not in selected or rank > selected[key][0]:
                selected[key] = (rank, path)
    return [selected[k][1] for k in dict.fromkeys(order) if k in selected]


class Picker:
    def __init__(self, root, models):
        folders = sorted((p for p in root.iterdir() if p.is_dir() and (p/'renders').is_dir()),
                         key=lambda p: p.name.casefold())
        if not folders:
            raise ValueError(tr('作品内に renders がありません。①の DRIVE_ROOT を確認してください。',
                                'No renders folders. Check DRIVE_ROOT in ①.'))
        def dropdown(title, items=()):
            return widgets.Dropdown(description=title, options=items, layout=widgets.Layout(width='99%'),
                                    style={'description_width':'88px'})
        self.project = dropdown(tr('作品','Project'), [(p.name, p.name) for p in folders])
        self.scope = dropdown(tr('対象','Scope'), [(tr('1テイク','One take'), 'one'),
                              (tr('全カットの最新テイク（カットインを含む）',
                                  'Latest take per cut, including inserts'), 'latest')])
        self.take = dropdown(tr('動画','MP4'))
        self.mode = dropdown(tr('出力','Output'), [(mode_label(key), key) for key in MODES
                                                 if MODES[key][0] in models])
        self.mode.value = 'FHD_x4' if 4 in models else 'FHD_x2'
        self.notice = widgets.HTML()
        self.root = root
        self.project.observe(self.refresh, names='value')
        self.scope.observe(self.update, names='value')
        self.take.observe(self.update, names='value')
        self.refresh()
        self.panel = widgets.VBox([self.project, self.scope, self.take, self.mode, self.notice])

    def refresh(self, *_):
        self.files = []
        self.batch = []
        self.error = ''
        try:
            folder = self.root / self.project.value
            self.files = renders(folder)
            self.batch = latest(folder, self.files)
        except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
            self.error = tr('一括処理には有効な project.json が必要です。','Batch requires a valid project.json. ') + str(exc)
        self.take.options = [p.name for p in self.files]
        if self.files:
            self.take.value = max(self.files, key=lambda p: p.stat().st_mtime_ns).name
        self.update()

    def update(self, *_):
        batch = self.scope.value == 'latest'
        self.take.disabled = batch or not self.files
        selection = self.selection()
        n = len(selection)
        summary = tr(f'③で {n} 本を処理', f'Run ③ for {n} clips') if n else tr('該当する動画がありません','No matching clips')
        desc = self.error if batch and self.error else ', '.join(p.name for p in selection)
        self.notice.value = ('<div style="background:#141d2a;color:#8ce6cf;padding:10px;border-radius:8px">'
                             f'<b>{summary}</b><div style="color:#d5dfeb;max-height:88px;overflow:auto;'
                             f'overflow-wrap:anywhere">{html.escape(desc)}</div></div>')

    def selection(self):
        if self.scope.value == 'latest':
            return list(self.batch)
        return [p for p in self.files if p.name == self.take.value]


class Meter:
    def __init__(self):
        self.text = widgets.HTML()
        self.bar = widgets.IntProgress(min=0, max=100, layout=widgets.Layout(width='99%'),
                                       style={'bar_color':'#32aa94'})
        display(widgets.VBox([self.text, self.bar]))
        self.prev = 0

    def show(self, label, pct=0):
        self.text.value = ('<div style="background:#141d2a;color:#a2f4db;padding:9px;'
                           'border-radius:6px;overflow-wrap:anywhere">' + html.escape(label) + '</div>')
        self.bar.value = int(pct)

    def frame(self, done, total):
        now = time.perf_counter()
        if now - self.prev > 0.8 or done == total:
            self.prev = now
            self.show(f'{self.prefix} · {done}/{total} · {now-self.begin:.1f} s', 100*done/total)


def copy_verified(src, dst):
    tmp = dst.with_name('.' + uuid.uuid4().hex + '.part')
    try:
        shutil.copyfile(src, tmp)
        if src.stat().st_size != tmp.stat().st_size:
            raise IOError(f'Incomplete copy {src.name}')
        if dst.exists():
            raise FileExistsError(dst)
        tmp.rename(dst)
    finally:
        tmp.unlink(missing_ok=True)


def run_trial(selection, model, scratch, results, setup_s, mode, history):
    if not selection:
        raise ValueError(tr('②で対象を選んでください。','Select clips in ②.'))
    start = time.perf_counter()
    meter = Meter()
    run_id = datetime.now(timezone(timedelta(hours=9))).strftime('%Y%m%d-%H%M%S')
    out = selection[0].parent.parent / 'upscaled' / ('EfRLFN_' + mode) / (run_id + '-' + uuid.uuid4().hex[:6])
    out.mkdir(parents=True)
    print(mode_label(mode))
    print(tr('保存先', 'Output'), out)
    print(tr('中断後も保存済みのMP4と計測CSVは残ります。','Completed MP4s and timings survive interruption.'))
    warmed = set()
    rows = []
    proc = psutil.Process()
    for i, path in enumerate(selection, 1):
        meter.prefix = f'{i}/{len(selection)} · {path.name}'
        t0 = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory(dir=scratch) as work:
                source, dest = Path(work)/'source.mp4', Path(work)/'result.mp4'
                meter.show(meter.prefix + tr(' · Driveから読込', ' · Reading Drive'))
                copy_verified(path, source)
                t1 = time.perf_counter()
                info = probe(source)
                w, h = info['width'], info['height']
                rect = framing(mode, w, h)
                left, top, cw, ch, ow, oh = rect
                render = resize_output(model, mode, rect)
                t2 = time.perf_counter()
                torch.cuda.reset_peak_memory_stats()
                if (w, h) not in warmed:
                    meter.show(meter.prefix + tr(' · GPU準備', ' · Warming up'))
                    render(bytes(w*h*3), w, h)
                    warmed.add((w, h))
                meter.begin = time.perf_counter()
                stats = process(source, dest, info, render, info['frames'], on_frame=meter.frame,
                                output_size=(ow,oh))
                before_save = time.perf_counter()
                meter.show(meter.prefix + tr(' · Driveへ保存', ' · Saving to Drive'), 100)
                target = out / path.name
                copy_verified(dest, target)
                saved = time.perf_counter()
                results.append((path, target, mode, rect))
                if mode.startswith('FHD_'):
                    history.setdefault(path, {})[mode] = target
                row = dict(file=path.name, frames=info['frames'], source_s=info['frames']/24,
                           width=w, height=h, output_w=ow, output_h=oh, drive_in_s=t1-t0,
                           probe_s=t2-t1, warmup_s=meter.begin-t2, process_s=stats['wall_s'],
                           process_fps=stats['fps'], check_s=before_save-meter.begin-stats['wall_s'],
                           drive_out_s=saved-before_save, total_s=saved-t0, output_MB=stats['mb'],
                           audio='verified' if info['audio_sha256'] else 'none',
                           gpu=model.metadata['gpu'], peak_alloc_MiB=model.memory()['peak_alloc_mib'],
                           peak_reserved_MiB=model.memory()['peak_reserved_mib'],
                           python_RSS_MiB=proc.memory_info().rss/2**20, setup_s_run=setup_s,
                           elapsed_run_s=saved-start, torch_version=str(torch.__version__),
                           model_sha256=model.metadata['sha256'], output_mode=mode,
                           model_scale=model.scale, checkpoint=model.metadata['checkpoint'],
                           crop_left=left, crop_top=top, crop_w=cw, crop_h=ch)
                rows.append(row)
                with (out/'timings.csv').open('a', newline='', encoding='utf-8') as handle:
                    writer = csv.DictWriter(handle, fieldnames=row.keys())
                    if i == 1:
                        writer.writeheader()
                    writer.writerow({k: round(v,4) if isinstance(v,float) else v for k,v in row.items()})
        except BaseException:
            meter.show(meter.prefix + tr(' · 停止しました', ' · Stopped'))
            raise
    elapsed = time.perf_counter()-start
    length = sum(row['source_s'] for row in rows)
    processing = sum(row['process_s'] for row in rows)
    io_s = sum(row['drive_in_s'] + row['drive_out_s'] for row in rows)
    meter.show(tr(f'完了 · {len(rows)} 本 · 映像 {length:.2f} 秒 · ③の合計 {elapsed:.2f} 秒',
                  f'Done · {len(rows)} files · {length:.2f} s video · {elapsed:.2f} s in ③'), 100)
    print(tr('③の合計','Step ③ total'), f'{elapsed:.2f} s · {len(rows)} MP4 · {length:.2f} s video')
    print(tr('動画処理','Processing'), f'{processing:.2f} s · {24*length/processing:.2f} fps',
          ' | Drive', f'{io_s:.2f} s | GPU peak {max(r["peak_alloc_MiB"] for r in rows):.1f} MiB')
    print(tr('実時間比（③の時間÷映像尺）','Elapsed / video length'), f'{elapsed/length:.2f}×',
          tr(' · 4分曲の単純換算',' · 4 min projection'), f'{4*elapsed/length:.1f} min')
    print(tr('準備や転送の影響は短い動画ほど大きくなります。','Short runs magnify startup and transfer costs.'))
    print(out/'timings.csv')


def compare_video(result, scratch, start, left, top, history, compare_fhd):
    # Crop the two versions at native output resolution, keeping playback small.
    source, target, mode, rect = result
    x, y, cw, ch, ow, oh = rect
    pair = source, target
    adjust = f'crop={cw}:{ch}:{x}:{y}:exact=1,scale={ow}:{oh}:flags=bicubic,setsar=1,'
    label = tr('左　元映像の通常拡大　　右　','Left   Bicubic       Right   ') + mode_label(mode)
    if compare_fhd:
        versions = history.get(source, {})
        if not all(k in versions for k in ('FHD_x2', 'FHD_x4')):
            raise ValueError(tr('同じ動画をフルHDの両方式で③から処理してください。',
                                'Run ③ with both Full HD modes on this take first.'))
        pair = versions['FHD_x2'], versions['FHD_x4']
        adjust = ''
        label = tr('フルHD　左　2倍モデル　　右　4倍モデル（標準）',
                   'Full HD   Left   2× model       Right   4× model (default)')
    with tempfile.TemporaryDirectory(dir=scratch) as work:
        preview = Path(work)/'compare.mp4'
        args = ['ffmpeg','-v','error','-nostdin']
        for file in pair:
            args += ['-ss', str(max(0, start)), '-i', str(file)]
        crop = (rf'crop=min(iw\,448):min(ih\,360):'
                f'(iw-ow)*{left}/100:(ih-oh)*{top}/100')
        graph = f'[0:v]{adjust}{crop}[a];[1:v]{crop}[b];[a][b]hstack=shortest=1[v]'
        sp.run([*args, '-filter_complex',graph,'-map','[v]','-t','4','-an','-c:v','libx264',
                '-preset','veryfast','-crf','13','-pix_fmt','yuv420p','-movflags','faststart',preview],check=True)
        if preview.stat().st_size < 512:
            raise ValueError(tr('開始秒を短くしてください。','Choose an earlier start.'))
        print(pair[0].name)
        print(label)
        display(Video(data=preview.read_bytes(), embed=True, mimetype='video/mp4', width=896))
