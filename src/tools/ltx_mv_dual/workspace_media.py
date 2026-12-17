"""Frame handles and live take metadata for the MV-only GPU workspaces."""
import base64
import re
import subprocess
import time
import uuid

from ltx25_core import FPS, LONG_MAX_SECONDS, MAX_SECONDS, run_media
from mv_contract import inside, load_json
from mv_preview import RenderReader, take_prefix
from mv_runtime import atomic_json


def padding(raw=None, default=None):
    """None on either side is an explicit inheritance choice, never a previous cut."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict) or raw.keys() - {'pre', 'post'}:
        raise ValueError('前後フレームを確認 / Check frame padding')
    out = {}
    for side in ('pre', 'post'):
        n = raw.get(side)
        if n is None and default is not None:
            n = default[side]
        if n is not None and (type(n) is not int or not 0 <= n <= FPS):
            raise ValueError('前後は各0〜24フレーム / Use 0–24 frames on each side')
        out[side] = n
    return out


ZERO = dict(pre=0, post=0)


def project_padding(root, project_id, change=None):
    path = inside(root, 'progress/padding.default.json')
    if change is not None:
        value = padding(change, ZERO)
        atomic_json(path, dict(project_id=project_id, padding=value))
        return value
    if path.is_file():
        saved = load_json(path)
        if saved.get('project_id') == project_id:
            return padding(saved.get('padding'), ZERO)
    return dict(ZERO)


def frame_window(plan, handles):
    pre, post = handles['pre'], handles['post']
    count = plan['frames'] + pre + post
    if count > LONG_MAX_SECONDS * FPS:
        raise ValueError('前後込みで30秒以内にしてください / Limit including padding is 30 seconds')
    plan.update(pre_frames=pre, post_frames=post, window_frames=count,
                generation_frames=1 + 8 * ((count - 1 + 7) // 8))


def conditioning(audio, directory, plan):
    # Playback always uses the original scene.wav. Seek only the extended interval
    # for guidance. Silence at either song boundary and after the requested tail
    # keeps the 8n+1 rounding from introducing lyrics from an adjacent scene.
    start = plan['start'] - plan['pre_frames'] / FPS
    lead = round(max(0, -start) * 44100)
    window = round(plan['window_frames'] * 44100 / FPS)
    total = round(plan['generation_frames'] * 44100 / FPS)
    filters = (f'aresample=44100,adelay={lead}S:all=1,atrim=end_sample={window},'
               f'apad=whole_len={total},atrim=end_sample={total}')
    run_media(['ffmpeg', '-v', 'error', '-nostdin', '-ss', f'{max(0,start):.9f}',
               '-i', audio, '-map', '0:a:0', '-vn', '-af', filters,
               '-ac', '2', '-c:a', 'pcm_f32le', directory / 'conditioning.wav'])


class WorkspaceReader(RenderReader):
    """Keep saved tokens separate from list scans that can be in flight during a save."""
    def __init__(self):
        super().__init__()
        self.recent = {}

    def register(self, drive, folder, path, cut, tag, method):
        match = re.match(re.escape(take_prefix(cut)) + r'_T([0-9]+)_', path.name, re.I)
        if not match:
            return None
        token = uuid.uuid4().hex
        self.recent[token] = (drive, folder, path)
        return dict(token=token, name=path.name, take=int(match[1]), model=tag, method=method)

    @staticmethod
    def first_frame(path, stopped):
        """Read one video frame on the preview worker, never on the inference worker."""
        if stopped.is_set():
            return None
        size = path.stat().st_size
        args = ['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-filter_threads', '1',
                '-protocol_whitelist', 'file', '-f', 'mov', '-i', str(path), '-map', '0:v:0',
                '-an', '-sn', '-dn', '-frames:v', '1', '-vf',
                'scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2',
                '-c:v', 'mjpeg', '-threads', '1', '-q:v', '4', '-f', 'image2pipe', 'pipe:1']
        deadline = time.monotonic() + 25
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                while not stopped.is_set():
                    if time.monotonic() >= deadline:
                        raise TimeoutError('First frame timed out')
                    try:
                        data, _ = proc.communicate(timeout=.08)
                    except subprocess.TimeoutExpired:
                        continue
                    if proc.returncode or not data:
                        raise ValueError('先頭フレームを取得できません / First frame unavailable')
                    if not stopped.is_set():
                        return dict(bytes=size, src='data:image/jpeg;base64,' + base64.b64encode(data).decode('ascii'))
                    break
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()

    def read(self, app, drive_root, request, stopped):
        if request['op'] in ('download_begin', 'first_frame'):
            token = request['args'].get('result_id')
            saved = self.recent.get(token)
            if saved and saved[:2] == (drive_root, request['folder']) and app.drive_root == drive_root:
                if self.scope != saved[:2]:
                    self.scope, self.paths = saved[:2], {}
                self.paths[token] = saved[2]
            if request['op'] == 'first_frame':
                if self.scope != (drive_root, request['folder']) or app.drive_root != drive_root:
                    raise ValueError('動画一覧を更新 / Refresh videos')
                return self.first_frame(self.checked(self.paths.get(token)), stopped)
        return super().read(app, drive_root, request, stopped)


class WorkspaceMixin:
    def scene(self, folder, cut_id, *, reset_draft=False):
        v = super().scene(folder, cut_id, reset_draft=reset_draft)
        v['padding_default'] = project_padding(inside(self.drive_root, folder), v['mv_context']['project_id'])
        v['padding'] = padding(v.get('padding'))
        v.pop('long_mode', None)
        return v

    def dispatch(self, action, values=None):
        if action == 'padding_default':
            with self.lock:
                if self.state['busy'] or self.pending_save or self.repair_pending:
                    raise RuntimeError('処理完了後に変更 / Wait until idle')
                root, plan = self.project(values['folder'])
                return project_padding(root, plan['project_id'], values['padding'])
        if action in ('mv_generate', 'mv_draft', 'preview'):
            values = dict(values or {})
            values['padding'] = padding(values.get('padding'))
            expected = values.pop('padding_default', None)
            values.pop('long_mode', None)
            if action != 'mv_draft':
                ctx = values['mv_context']
                root, plan = self.project(ctx['folder'])
                default = project_padding(root, plan['project_id'])
                if expected is not None and expected != default:
                    raise ValueError('前後の作品標準が変更されました。一覧を更新 / Defaults changed. Refresh projects.')
                values['padding'] = padding(values['padding'], default)
                values['long_mode'] = True  # The shared engine still gates its 30 s limit.
        return super().dispatch(action, values)

    def prepare_workspace_backend(self, plan, directory):
        # The duration policy concerns work before trimming, excluding grid rounding.
        # The dual-engine parent coalesces model switches with preventive restarts.
        frames = plan.get('window_frames', plan['frames'])
        changed = self.previous_engine != self.generation_tag
        reason = ('switch' if changed else 'duration' if frames > MAX_SECONDS * FPS else 'none')
        plan['restart_reason'] = reason if self.backend_used else 'none'
        meta = {k: plan[k] for k in ('frames','pre_frames','post_frames','window_frames',
                                     'generation_frames','restart_reason') if k in plan}
        if self.mv_active:
            self.mv_active['frame_plan'] = meta
        self.update(frame_plan=meta)
        return self.prepare_generation_backend(dict(plan, frames=frames), directory)

    def publish_result(self, context):
        super().publish_result(context)
        ctx = context.get('mv_context')
        if ctx and context.get('saved') and context.get('video_saved'):
            take = self.render_reader.register(self.drive_root, ctx['folder'], context['mv_file'], ctx['cut_id'],
                                               self.generation_tag, ctx.get('method', '8plus3'))
            self.update(result=dict(self.state['result'], preview_take=take))
