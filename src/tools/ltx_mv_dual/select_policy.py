"""Session policy for GPU notebook 11. No project or model selection lives here."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import quote

from ltx25_core import FPS
from ltx25_runtime import log_tail
from select_takes import TakeManagement
from select_upscale import UpscaleMixin

DEFAULTS = dict(flf_restart=True, guide_reserve='safe', restart_after=12, mp3_pcm=True)
FORMAT = 'mv-clip-runtime/1'


def validated(raw):
    if (not isinstance(raw,dict) or set(raw)!=set(DEFAULTS)
            or type(raw['flf_restart']) is not bool or type(raw['mp3_pcm']) is not bool
            or raw['guide_reserve'] not in ('safe','standard','off')
            or type(raw['restart_after']) is not int or not 1 <= raw['restart_after'] <= 30):
        raise ValueError('詳細設定を確認してください / Check advanced settings')
    return dict(raw)


def settings_path(root):
    path = root.resolve()/'settings'/'mv-clip.json'
    if path.resolve()!=path or path.is_symlink() or path.parent.is_symlink() or (path.parent/'project.json').exists():
        raise ValueError('settings フォルダを確認してください / Check the settings folder')
    return path


def read_settings(root):
    path = settings_path(root)
    if not path.exists():
        return dict(DEFAULTS)
    if not path.is_file() or path.stat().st_size>16384:
        raise ValueError('Invalid settings file')
    doc = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(doc,dict) or doc.get('format')!=FORMAT:
        raise ValueError('Unknown settings format')
    return validated(doc.get('settings'))


def save_settings(root, raw):
    values = validated(raw)
    path = settings_path(root)
    path.parent.mkdir(exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent,suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(dict(format=FORMAT,settings=values),f,indent=2)
            f.write('\n')
        os.replace(temp,path)
    finally:
        Path(temp).unlink(missing_ok=True)
    return values


def retry_reason(exc):
    # Match only the exception itself. A traceback may contain unrelated device names.
    msg = str(exc).partition('\nノード / Node:')[0].split('\nTraceback')[0][:3000].lower()
    if msg.startswith(('実行エンジンが停止しました / engine stopped','生成条件を受理できません / workflow rejected')):
        return None
    if re.search(r'cuda(?: error)?:? out of memory|torch\.cuda\.outofmemoryerror|'
                 r'torch\.outofmemoryerror: (?:allocation on device|cuda)|cuda_error_out_of_memory',msg):
        return 'cuda_oom'
    if 'cpu' in msg and 'cuda' in msg and (
            ('input type' in msg and 'weight type' in msg and 'should be the same' in msg)
            or 'expected all tensors to be on the same device' in msg):
        return 'device_mismatch'
    return None


def stamp(path):
    st = path.stat()
    return (path,st.st_size,st.st_mtime_ns)


class RuntimePolicy(UpscaleMixin, TakeManagement):
    pcm_cache = None
    _batch_cover = None

    def cancel_prompt(self, prompt_id):
        """Cancel only the job returned by /prompt, including pending jobs."""
        if not isinstance(prompt_id, str) or not prompt_id:
            raise ValueError('Missing ComfyUI prompt ID')
        route = '/api/jobs/' + quote(prompt_id, safe='') + '/cancel'
        self.update(message='中止を要求中 / Requesting cancellation')
        for attempt in range(2):
            reply = self.api(route, {}, timeout=5)
            if isinstance(reply, dict) and reply.get('cancelled') is True:
                self.update(message='中止受付済み・停止を確認中 / Waiting for the job to stop')
                return
            if not isinstance(reply, dict) or reply.get('cancelled') is not False:
                raise RuntimeError('Invalid ComfyUI cancellation response')
            # A no-op normally means the job finished. Retry once if it moved
            # from pending to running while the server was dequeuing it.
            queue = self.api('/queue', timeout=5)
            if not any(row[1] == prompt_id for key in ('queue_running', 'queue_pending')
                       for row in queue.get(key, [])):
                return
        raise RuntimeError('ComfyUI did not cancel this job')

    def load_preferences(self):
        self.settings_warning = False
        try:
            self.preferences = read_settings(self.drive_root)
        except (OSError, ValueError, RuntimeError):
            self.preferences = dict(DEFAULTS)
            self.settings_warning = True

    def settings_info(self):
        if not hasattr(self,'preferences'):
            self.load_preferences()
        return dict(current=dict(self.preferences), defaults=dict(DEFAULTS), warning=self.settings_warning)

    def publish_result(self, context):
        super().publish_result(context)
        self._batch_cover = None
        cover = context.pop('preview_cover', None)
        take = (self.state.get('result') or {}).get('preview_take')
        if cover and take and take.get('revision')==cover['revision']:
            self._batch_cover = (take['token'],cover)

    def dispatch(self, action, values=None):
        if action=='runtime_options':
            with self.lock:
                if values and 'save' in values:
                    if self.state['busy'] or self.pending_save or self.repair_pending or self.state['phase']=='finished':
                        raise RuntimeError('処理と保存の完了を待ってください / Wait for jobs and saves')
                    self.preferences = save_settings(self.drive_root,values['save'])
                    self.settings_warning = False
                return self.settings_info()
        reply = super().dispatch(action,values)
        # Include only the matching JPEG with a completed batch step. Keep it
        # out of persistent results, progress polls and ordinary status calls.
        if (action=='status' and (values or {}).get('batch_preview')
                and not reply.get('busy') and reply.get('phase')=='complete'):
            cover = self._batch_cover
            take = (reply.get('result') or {}).get('preview_take')
            if cover and take and cover[0]==take['token']:
                return dict(reply, batch_cover=cover[1])
        return reply

    def input_audio(self, values):
        source = values.get('audio','')
        if (values.get('audio_mode','file')!='file' or not source
                or Path(source).suffix.lower()!='.mp3' or not (self.preferences['mp3_pcm'] or values.get('_vocal_path'))):
            return source
        # Decode sequentially from time zero, once per source revision. Only one
        # complete song is retained. The original filename stays in the plan.
        path = Path(source).resolve()
        key = stamp(path)
        directory = self.root/'audio_cache'
        directory.mkdir(exist_ok=True)
        dest = directory/'song.wav'
        if self.pcm_cache and self.pcm_cache[0]==key and dest.is_file() and stamp(dest)==self.pcm_cache[1]:
            return str(dest)
        self.check_cancel()
        self.update(message='MP3を一時WAVに展開中 / Decoding MP3 to local WAV')
        with tempfile.TemporaryDirectory(dir=directory) as td:
            temp = Path(td)/'decoded.wav'
            command = ['ffmpeg','-nostdin','-v','error','-i',str(path),'-map','0:a:0','-vn',
                       '-ar','48000','-ac','2','-c:a','pcm_s16le',str(temp)]
            deadline = time.monotonic()+300
            with subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
                try:
                    while proc.poll() is None:
                        self.check_cancel()
                        if time.monotonic()>=deadline:
                            raise TimeoutError('MP3の展開が時間切れです / MP3 conversion timed out')
                        self.cancel.wait(.1)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
            self.check_cancel()
            if proc.returncode or not temp.is_file() or temp.stat().st_size<=80:
                raise RuntimeError('MP3の展開に失敗。音源と一時ディスクの空きを確認 / Check MP3 and free temporary space')
            if stamp(path)!=key:
                raise RuntimeError('音源が変更されました。再実行してください / Source audio changed. Retry.')
            temp.replace(dest)
            self.pcm_cache = (key,stamp(dest))
        return str(dest)

    def prepare_workspace_backend(self, plan, directory):
        # Exactly one preventive restart even when several rules match.
        frames = plan.get('window_frames',plan['frames'])
        reason = 'none'
        if self.backend_used:
            if self.previous_engine!=self.generation_tag:
                reason = 'switch'
            elif plan['mode']=='flf2v' and self.preferences['flf_restart']:
                reason = 'flf2v'
            elif frames > self.preferences['restart_after']*FPS:
                reason = 'duration'
        plan['restart_reason'] = reason
        meta = {k:plan[k] for k in ('frames','pre_frames','post_frames','window_frames','generation_frames',
                                     'restart_reason','guide_reserve','audio_prepared','voice') if k in plan}
        if self.mv_active:
            self.mv_active['frame_plan'] = meta
        self.update(frame_plan=meta)
        if reason=='none':
            return False
        if reason=='switch':
            return self.prepare_generation_backend(plan,directory)
        self.check_cancel()
        label = ('FLF2Vのため再起動中 / Restarting for FLF2V' if reason=='flf2v'
                 else '長尺のため再起動中 / Restarting for long clip')
        self.update(phase='restarting',message=label)
        self.record_phase('restarting')
        (directory/'backend-before-restart.log').write_text(log_tail(self.log,60000),encoding='utf-8')
        self.restart_backend()
        return True

    def submit_and_wait(self, graph):
        # Only the inference call is repeated. MP4 creation and Drive writes
        # are downstream; the original graph already contains the chosen seed.
        try:
            return super().submit_and_wait(graph)
        except RuntimeError as exc:
            self.check_cancel()
            reason = retry_reason(exc)
            if not reason or not self.mv_active:
                raise
            try:
                (self.last_job/'backend-before-retry.log').write_text(
                    str(exc)[:10000]+'\n'+log_tail(self.log,60000),encoding='utf-8')
            except OSError:
                pass
        meta = dict(self.mv_active.get('frame_plan',{}), retry_reason=reason)
        self.mv_active['frame_plan'] = meta
        self.update(phase='restarting', frame_plan=meta,
                    message='GPUエラーで再起動中 / Restarting after GPU error')
        self.record_phase('restarting')
        self.check_cancel()
        self.restart_backend()
        self.check_cancel()
        self.backend_used = True
        self.update(phase='generating',message='同じ設定で再試行中 / Retrying the same cut')
        self.record_phase('loading')
        return super().submit_and_wait(graph)
