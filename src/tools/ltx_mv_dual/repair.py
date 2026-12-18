"""One-shot face repair for 09. The notebook only handles filenames and job metadata."""
from fractions import Fraction
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid

from dual_engine import PROFILES
from ltx25_metrics import PerformanceRecorder
from ltx25_runtime import ColabApp, log_tail
from mv_contract import inside, load_json
from mv_preview import catalogue
from mv_runtime import atomic_json, fingerprint, save_flat_video
from ltx25_core import SIZES, FPS, LONG_MAX_SECONDS, parse_time
from workspace_media import WorkspaceMixin, padding, project_padding, ZERO
from reference import images, settings as reference_settings
from repair_files import QWEN

HERE = Path(__file__).parent
SIGMAS = '1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0'
IDENTITY = (' Image 1 is the shot to repair. Use the person in image 2 for facial identity, including eye shape, '
            'nose, lips and jawline. Reconstruct those features in the head pose, gaze, expression and mouth opening '
            'shown in image 1. Preserve the lighting, hair, framing and background of image 1.')


def node(kind, **inputs):
    return dict(class_type=kind, inputs=inputs)


def probe(path):
    data = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)],
                                   timeout=60)
    streams = json.loads(data)['streams']
    video = next(s for s in streams if s['codec_type'] == 'video')
    size = (video['width'], video['height'])
    count = int(video.get('nb_frames') or 0)
    if (size not in ((896,512), (512,896), (640,640)) or not 1 <= count <= 720
            or Fraction(video['avg_frame_rate']) != 24 or Fraction(video['r_frame_rate']) != 24):
        raise ValueError('MV生成の24fps・30秒以内のクリップを選択 / Select a 24 fps MV take up to 30s')
    audio = next((s['codec_name'] for s in streams if s['codec_type']=='audio'), None)
    return dict(width=size[0], height=size[1], count=count), audio


def settings(v):
    if v.get('engine') not in PROFILES or v.get('interval') not in (8,16,24,32,48,64):
        raise ValueError('補修エンジンと間隔を確認 / Invalid repair engine or interval')
    if not isinstance(v.get('prompt'),str) or len(v['prompt']) > 4500:
        raise ValueError('補修指示を確認 / Invalid instruction')
    for key, low, high in [('strength',0,1), ('confidence',.1,.99), ('padding',0,1.5), ('denoise',.05,1)]:
        if type(v.get(key)) not in (int,float) or not low <= v[key] <= high:
            raise ValueError('補修設定を確認 / Invalid setting: '+key)
    return {k:v[k] for k in ('folder','cut','source','engine','portrait','interval',
                              'strength','confidence','padding','denoise','prompt')}


def prepare_graph(job, dims, opt):
    g = json.loads((HERE/'repair_template.json').read_text(encoding='utf-8'))
    g['5309'] = node('MV09Read', job=job, **dims)
    interval = opt['interval']
    g['5370']['inputs'].update(crop_padding=opt['padding'], detection_confidence=opt['confidence'],
                               anchor_interval='16 frames (recommended)' if interval == 16 else f'{interval} frames')
    return g


def redraw(job, dims, opt):
    graph = prepare_graph(job, dims, opt)
    g = {k:graph[k] for k in ('5309','5370','split','1','2','3','4','11','13','collect')}
    g['1']['inputs']['unet_name'] = QWEN[0]['name']
    enc = g['11']['inputs']
    enc['prompt'] = opt['prompt'].strip() or enc['prompt']
    if opt['portrait']:
        g['identity'] = node('LoadImage', image=job+'/portrait.png')
        enc['images.image_2'] = ['identity',0]
        enc['prompt'] += IDENTITY
    g['schedule'] = node('ManualSigmas', sigmas=SIGMAS)
    g['euler'] = node('KSamplerSelect', sampler_name='euler')
    latent, schedule = ['11',2], ['schedule',0]
    if opt['denoise'] < 1:
        g['original'] = node('VAEEncode', pixels=['split',0], vae=['3',0])
        g['tail'] = node('SplitSigmas', sigmas=schedule, step=max(1,min(7,round(8*(1-opt['denoise'])))))
        latent, schedule = ['original',0], ['tail',1]
    g['12'] = node('SamplerCustom', model=['4',0], positive=['11',0], negative=['11',1],
                   cfg=1., add_noise=True, noise_seed=1, sampler=['euler',0], sigmas=schedule, latent_image=latent)
    g['anchors'] = node('SaveImage', images=['collect',0], filename_prefix=job+'/anchor')
    return g


def motion(job, dims, opt, count):
    if not 0 < count <= dims['count']+2:
        raise ValueError('補修画像の枚数を確認 / Invalid anchor count')
    g = prepare_graph(job, dims, opt)
    for k in ('1','2','3','4','11','12','13','collect','split','5357'):
        del g[k]
    files = {a['role']:a['name'] for a in PROFILES[opt['engine']][0]['files']}
    g['5285:215'] = node('UNETLoader', unet_name=files['transformer'], weight_dtype='default')
    g['5285:256'] = node('VAELoader', vae_name=files['video_vae'])
    if opt['engine']=='LTX23':
        g['5285:216'] = node('DualCLIPLoader', type='ltxv', clip_name1=files['text'], clip_name2=files['projection'])
    else:
        g['5285:216'] = node('CLIPLoader', type='ltxv', clip_name=files['text'], device='default')
    g['1241']['inputs']['frame_rate'] = 24.
    g['5331'] = node('MV09Save', job=job, images=['5330',0], repaired=['5330',2])
    prev = None
    for i in range(count):
        key = f'anchor{i}'
        g[key] = node('LoadImage', image=f'{job}/{i}.png')
        if prev:
            g[f'batch{i}'] = node('ImageBatch', image1=[prev,0], image2=[key,0])
            key = f'batch{i}'
        prev = key
    g['4880']['inputs'].update(optional_cond_images=[prev,0], cond_image_strength=opt['strength'])
    return g


def get_take(root, plan, opt):
    groups, paths = catalogue(root, plan)
    for group in groups:
        if group['id'] and group['id'] == opt['cut']:
            for take in group['takes']:
                if take['name'] == opt['source']:
                    return paths[take['token']]
    raise ValueError('動画一覧を更新してテイクを再選択 / Refresh videos and select an MV take')


def save_repair(app, task):
    opt = task['options']
    root, plan = app.project(opt['folder'])
    if plan['project_id'] != task['project_id']:
        raise ValueError('作品が変更されました / Project changed')
    if 'target' not in task:
        get_take(root, plan, opt)
        # Strip only the original take and engine markers, preserving the trailing timecode.
        suffix = re.sub(r'^.{1,24}?_T\d+_(?:LTX2[35]_)?(?:F8_)?(?:FIX_)?', '', opt['source'], flags=re.I)
        clip = task['clip']
        if clip.name != suffix:
            new = clip.with_name(suffix)
            if new.exists():
                raise FileExistsError(new)
            task['clip'] = clip.rename(new)
        task['target'] = save_flat_video(inside(root,'renders'), task['clip'], opt['cut'], opt['engine']+'_FIX')
    target = task['target']
    atomic_json(inside(root,'progress/'+target.stem.rsplit('_FIX_',1)[0]+'.repair.json'),
                dict(project_id=plan['project_id'], options=opt, destination=target.name,
                     anchors=task['count'], model=opt['engine'], seed=1, redraw='Qwen Image 2.1 Turbo'))
    return target.name


def check_cut(row, prefs, portraits, defaults=ZERO):
    """Check the effective draft using metadata only. No media or graph preparation."""
    row['engine_choice'] = prefs.get('engine', 'inherit')
    legacy = 'full8' if prefs.get('method') == 'full8' else 'inherit'
    row['method_choice'] = prefs.get('method_choice', legacy)
    if row['engine_choice'] not in ('inherit', 'LTX23', 'LTX25') or row['method_choice'] not in ('inherit', 'full8', '8plus3'):
        return 'draft'
    try:
        ref = reference_settings(prefs.get('reference'))
    except (TypeError, ValueError):
        return 'draft'
    row['portrait'] = ref['name'] if ref['enabled'] else ''
    if prefs.get('shape', 'landscape') not in SIZES or prefs.get('fit', 'crop') not in ('crop', 'contain'):
        return 'draft'
    try:
        row['padding'] = padding(prefs.get('padding'))
        handles = padding(row['padding'], defaults)
        limit = LONG_MAX_SECONDS
        if row['audio_mode'] == 'file':
            seconds = parse_time(prefs.get('end', row['end'])) - parse_time(prefs.get('start', row['start']))
            limit += 1e-6
        else:
            seconds = float(prefs.get('seconds', row['seconds']))
        if not 1 <= seconds <= limit:
            return 'duration'
        row['run_seconds'] = seconds
        if int(seconds * FPS + 0.5) + sum(handles.values()) > LONG_MAX_SECONDS * FPS:
            return 'padding'
    except (ValueError, TypeError, OverflowError):
        return 'duration'
    try:
        if not -1 <= int(str(prefs.get('seed', -1))) <= 2**53 - 1:
            return 'seed'
    except ValueError:
        return 'seed'
    prompt = prefs.get('prompt', row['prompt'])
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 12000:
        return 'prompt'
    if ref['enabled'] and ref['name'] not in portraits:
        return 'portrait'
    return ''


class RepairMixin(WorkspaceMixin):
    repair_pending = None

    def workspace_cuts(self, values):
        info = super().dispatch('mv_cuts', values)
        root, plan = self.project(values['folder'])
        info['padding_default'] = project_padding(root, plan['project_id'])
        drafts = inside(root, 'progress')
        names = {p.name for p in drafts.glob('*.draft.json')}
        for row, cut in zip(info['cuts'], plan['cuts']):
            name = cut['id'] + '.draft.json'
            prefs = {}
            try:
                if name in names:
                    saved = load_json(inside(drafts, name))
                    if saved.get('fingerprint') == fingerprint(plan, cut):
                        prefs = saved.get('values', {})
                row['issue'] = check_cut(row, prefs, info['reference_files'], info['padding_default'])
            except (AttributeError, TypeError, ValueError, OSError):
                # Keep other cuts usable and allow an explicit reset of this draft.
                row['issue'] = 'draft'
        return info

    def status_log(self, requested, error):
        return {'log_tail': log_tail(self.log)} if requested or error else {}

    def dispatch(self, action, values=None):
        if action == 'generate':
            raise ValueError('作品とカットを選択してください / Select an MV project and cut')
        with self.lock:
            if self.repair_pending and action in ('finish','restart','mv_generate','preview','repair'):
                raise RuntimeError('補修の保存を再試行 / Retry saving the repaired take first')
            if action in ('portraits', 'portrait_thumbnail'):
                root, _ = self.project(values['folder'])
                files = images(root)
                if action == 'portraits':
                    return files
                if values['name'] not in files:
                    raise ValueError('参照一覧を更新 / Refresh portraits')
                path = inside(root, 'references/' + values['name'])
                return super().dispatch('image_thumbnail', {'path': str(path)})
            if action == 'mv_cuts':
                return self.workspace_cuts(values)
            if action == 'mv_generate':
                result = super().dispatch(action, values)
                self.state['frame_plan'] = None
                ctx = values['mv_context']
                def chosen(key):
                    mode = values.get(key, 'inherit')
                    return values.get(key + '_default') if mode == 'inherit' else mode
                self.state['workspace_job'] = dict(folder=ctx['folder'], cut=ctx['cut_id'],
                                                   engine=chosen('engine'), method=chosen('method'))
                return result
            if action in ('repair','repair_retry'):
                if self.state['busy'] or self.pending_save:
                    raise RuntimeError('処理中または保存待ち / Busy or pending save')
                if action == 'repair_retry':
                    if not self.repair_pending:
                        raise ValueError('再保存対象なし / Nothing to retry')
                    opts = None
                else:
                    if not self.ready:
                        raise RuntimeError('①を再実行 / Run ① again')
                    opts = settings(values)
                    self.state['frame_plan'] = None
                    self.state['workspace_job'] = {k: opts[k] for k in ('folder','cut','source','engine')}
                self.cancel.clear()
                self.elapsed_offset = 0
                self.state.pop('mv_cut_id', None)
                self.state.update(busy=True, operation='repair', started=time.monotonic(), elapsed_seconds=None,
                                  error='', phase='preparing', message='顔補修を準備 / Preparing repair',
                                  performance=None, repair_file='', last_seed=None, result=None)
                try:
                    self.pool.submit(self.repair_worker, opts)
                except Exception:
                    self.state['busy'] = False
                    raise
                return {'ok':True}
        result = super().dispatch(action, values)
        if action == 'status':
            result.update(self.status_log((values or {}).get('logs'), result.get('error')))
            result['hardware'] = {k: self.info.get(k) for k in
                                  ('gpu','vram_gib','ram_gib','torch','comfy_pin','version') if self.info}
            return dict(result, repair_retry=bool(self.repair_pending))
        return result

    def repair_phase(self, phase, message):
        self.record_phase(phase)
        self.update(phase=phase, message=message)

    def repair_passes(self, opt, folder):
        from PIL import Image, ImageOps
        root, plan = self.project(opt['folder'])
        source = get_take(root, plan, opt)
        local = folder/'source.mp4'
        shutil.copyfile(source, local)
        dims, audio = probe(local)
        if opt['portrait']:
            if opt['portrait'] not in images(root):
                raise ValueError('参照画像を再選択 / Reselect portrait')
            with Image.open(inside(root,'references/'+opt['portrait'])) as im:
                ImageOps.exif_transpose(im).convert('RGB').save(folder/'portrait.png')
        self.check_cancel()
        if self.backend_used:
            self.repair_phase('restarting','顔補修用にメモリを解放 / Releasing previous models')
            self.restart_backend()
        self.repair_phase('fix_image','1/2 顔追跡・Qwen Turboで補修 / Tracking and redrawing')
        job = folder.name
        result = ColabApp.submit_and_wait(self, redraw(job, dims, opt))
        anchors = result['outputs']['anchors']['images']
        for i, item in enumerate(anchors):
            if item['subfolder'] != job or item['type'] != 'output' or Path(item['filename']).name != item['filename']:
                raise ValueError('Unexpected anchor path')
            (self.backend_output/job/item['filename']).replace(folder/f'{i}.png')
        graph = motion(job, dims, opt, len(anchors))
        self.repair_phase('restarting',f'{len(anchors)}枚 · Qwenを解放 / Releasing Qwen after {len(anchors)} images')
        self.restart_backend()
        tag = opt['engine']
        self.repair_phase('fix_motion',f'2/2 {tag} · 動きの復元と合成 / Restoring motion and compositing')
        self.previous_engine = tag
        self.backend_used = True
        ColabApp.submit_and_wait(self, graph)
        self.check_cancel()
        clip = folder/'fixed.mp4'
        if probe(clip) != (dims, audio):
            raise RuntimeError('コマ数・寸法・音声を確認 / Output verification failed')
        return dict(clip=clip, options=opt, project_id=plan['project_id'], count=len(anchors))

    def repair_worker(self, opt):
        job = 'fix_'+uuid.uuid4().hex if opt else self.repair_pending['job']
        folder = self.input_root/job
        phase, message, error, name = 'error', '', '', ''
        self.recorder = PerformanceRecorder()
        self.recorder.start()
        try:
            if opt:
                folder.mkdir()
                task = self.repair_passes(opt, folder)
                self.check_cancel()
                self.repair_pending = dict(task, job=job)
            self.repair_phase('saving','補修テイクを保存 / Saving new take')
            name = save_repair(self, self.repair_pending)
            self.repair_pending = None
            phase, message = 'done', '補修を保存しました / Repaired take saved: '+name
        except Exception as exc:
            phase = 'cancelled' if isinstance(exc, InterruptedError) else 'error'
            message = '中止しました / Cancelled' if phase=='cancelled' else '顔補修エラー / Repair failed'
            error = str(exc)
            if self.process is not None and self.process.poll() is not None:
                error += '\n'+log_tail(self.log, 1800)
        finally:
            if opt:
                self.repair_phase('restarting','通常生成に復帰中 / Restoring generation backend')
                try:
                    self.stop_backend()
                    self.start_backend()
                    self.previous_engine = None
                except Exception as exc:
                    error += '\n通常生成の復帰には①を再実行 / Rerun ① to restore generation: '+str(exc)
                shutil.rmtree(self.backend_output/job, ignore_errors=True)
            if not self.repair_pending:
                shutil.rmtree(folder, ignore_errors=True)
            metrics = self.recorder.stop()
            self.recorder = None
            self.update(busy=False, operation='repair', phase=phase, message=message, error=error,
                        repair_file=name, performance=metrics, elapsed_seconds=self.operation_elapsed())
