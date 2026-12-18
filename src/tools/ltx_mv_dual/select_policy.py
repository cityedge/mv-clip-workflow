"""Session policy for GPU notebook 11. No project or model selection lives here."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import quote

import ltx25_runtime
from ltx25_core import FPS
from ltx25_runtime import log_tail
from select_monitor import StatusTimeout
from select_takes import TakeManagement
from select_upscale import UpscaleMixin

DEFAULTS = dict(flf_restart=True, guide_reserve='safe', restart_after=12, mp3_pcm=True,
                free_after_generate=False, history_timeout=30, msr_pre=12)
FORMAT = 'mv-clip-runtime/1'


def validated(raw):
    if (not isinstance(raw,dict) or set(raw)!=set(DEFAULTS)
            or type(raw['flf_restart']) is not bool or type(raw['mp3_pcm']) is not bool
            or type(raw['free_after_generate']) is not bool
            or type(raw['history_timeout']) is not int or not 5 <= raw['history_timeout'] <= 120
            or type(raw['msr_pre']) is not int or not 0 <= raw['msr_pre'] <= FPS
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
    raw = doc.get('settings')
    if isinstance(raw, dict):
        raw.setdefault('free_after_generate', False)  # v1.0/v1.1, keep other choices
        raw.pop('history_retries', None)  # v1.2.0 used a separate retry count
        for key in ('history_timeout', 'msr_pre'):
            raw.setdefault(key, DEFAULTS[key])
    return validated(raw)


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


class CudaRecoveries:
    """Match only PyTorch's successful retry, preserving sub-millisecond log times."""
    pattern = re.compile(
        r'\[W(\d{4} \d{2}:\d{2}:\d{2}\.\d{1,9})\s+CUDAMallocAsyncAllocator\.cpp:\d+\]\s*'
        r'\[cudaMallocAsync\]\s+recovered from an allocation failure by trimming the pool and retrying\.')

    def __init__(self):
        self.marks = ()
        self.active = None
        self.pending = False
        self.before_restart = ()

    def mark(self, phase):
        if self.active and (not self.marks or self.marks[-1][1:] != (*self.active, phase)):
            self.marks = (*self.marks[-255:], (datetime.now(), *self.active, phase))

    @contextmanager
    def job(self, operation, cut):
        self.before_restart = ()
        self.active = (operation, cut)
        self.mark('preparing')
        try:
            yield
        finally:
            self.mark(None)
            self.active = None
            self.pending = True

    def parse(self, text):
        if not isinstance(text, str) or 'cudaMallocAsync' not in text:
            return []
        marks = self.marks
        now = datetime.now()
        result = {}
        for stamp in self.pattern.findall(re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]', '', text)):
            if stamp in result:
                continue
            event = result[stamp] = dict(time=stamp)
            # PyTorch uses the host's local clock and omits the year. Resolve
            # against recent stage boundaries, including runs across New Year.
            for year in (now.year, now.year-1):
                try:
                    at = datetime.strptime(str(year)+stamp[:20], '%Y%m%d %H:%M:%S.%f')
                except ValueError:
                    break
                if at > now:
                    continue
                for start, operation, cut, phase in reversed(marks):
                    if start <= at:
                        if phase:
                            event.update(operation=operation, cut=cut, phase=phase)
                        break
                break
        return list(result.values())


class RuntimePolicy(UpscaleMixin, TakeManagement):
    initial_engine = 'LTX23'
    owns_backend = False
    pcm_cache = None
    _batch_cover = None

    def __init__(self, *args, **kwargs):
        self.cuda_recoveries = CudaRecoveries()
        super().__init__(*args, **kwargs)

    def work(self, action, values):
        if action != 'generate':
            return super().work(action, values)
        self.update(history_retries_used=0)
        with self.cuda_recoveries.job(action, (values.get('mv_context') or {}).get('cut_id')):
            return super().work(action, values)

    def repair_worker(self, opt):
        self.update(history_retries_used=0)
        with self.cuda_recoveries.job('repair', (opt or {}).get('cut')):
            return super().repair_worker(opt)

    def record_phase(self, phase):
        self.cuda_recoveries.mark(phase)
        return super().record_phase(phase)

    def attach_recoveries(self, reply):
        # No additional log polling during inference. Check the tail once at
        # completion even if the Monitor tab was never opened.
        log = reply.get('log_tail', reply.get('text'))
        if self.cuda_recoveries.pending:
            self.cuda_recoveries.pending = False
            if log is None:
                try:
                    log = self.status_log(True, reply.get('error')).get('log_tail')
                except Exception:
                    pass
        events = [*self.cuda_recoveries.before_restart, *self.cuda_recoveries.parse(log)]
        if events:
            reply['cuda_recoveries'] = events

    def engine_exited(self):
        # Windows connects to an external server. Only SelectApp owns a child.
        return False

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

    def error_report(self):
        """On demand only. A missing engine must not prevent a memory/log snapshot."""
        state = self.state.copy()
        job = state.get('workspace_job') or {}
        op = state.get('operation')
        cut = job.get('cut') if op in ('generate','repair') else None
        if op == 'upscale':
            cut = state.get('upscale_cut')
        result = dict(measured_ms=int(time.time()*1000), operation=op, phase=state.get('phase'),
                      busy=state.get('busy'), cut=cut, step=getattr(self.recorder,'current',None),
                      error=state.get('error'), backend={}, connection='unknown')
        if op in ('generate','repair'):
            result.update({k:job.get(k) for k in ('mode','engine','method')})
        if op == 'upscale':
            result.update(completed=state.get('upscale_done'), total=state.get('upscale_total'),
                          take=state.get('upscale_take'), quality=state.get('upscale_quality'))
        if hasattr(self,'engine_status'):
            result['backend'] = self.engine_status()
        try:
            # Same platform-specific probe as generation, without starting a recorder.
            result['memory'] = ltx25_runtime.PerformanceRecorder().probe()
        except Exception:
            result['memory'] = None
        if getattr(self,'offline',False):
            result['connection'] = 'offline'
        elif result['backend'].get('exit_code') is not None:
            result['connection'] = 'exited'
        else:
            try:
                # Read-only liveness check. Do not request the queue or any prompts.
                stats = self.api('/system_stats', timeout=0.65)
                result['connection'] = 'responding' if isinstance(stats,dict) and 'system' in stats else 'unknown'
            except Exception:
                result['connection'] = 'unreachable'
        try:
            result.update(self.status_log(True,state.get('error')))
            result.setdefault('log_status','ok' if result.get('log_tail') else 'empty')
        except Exception:
            result['log_status'] = 'unavailable'
        self.attach_recoveries(result)
        return result

    def dispatch(self, action, values=None):
        if action=='error_report':
            return self.error_report()
        if action=='runtime_options':
            with self.lock:
                if values and 'save' in values:
                    if self.state['busy'] or self.pending_save or self.repair_pending or self.state['phase']=='finished':
                        raise RuntimeError('処理と保存の完了を待ってください / Wait for jobs and saves')
                    self.preferences = save_settings(self.drive_root,values['save'])
                    self.settings_warning = False
                return self.settings_info()
        reply = super().dispatch(action,values)
        if action in ('status','logs'):
            self.attach_recoveries(reply)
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
        if self.engine_exited():
            reason = 'engine_exit'
        elif self.backend_used:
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
        label = {'flf2v':'FLF2Vのため再起動中 / Restarting for FLF2V',
                 'duration':'長尺のため再起動中 / Restarting for long clip',
                 'engine_exit':'停止したComfyUIを復旧中 / Recovering stopped ComfyUI'}[reason]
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
        except Exception as exc:
            self.check_cancel()
            # A dead worker can surface as a socket error, a failed HTTP call
            # or an execution error. Never resubmit on a disconnect alone.
            if self.engine_exited():
                reason = 'engine_exit'
            elif self.owns_backend and isinstance(exc, StatusTimeout):
                # The dedicated Colab worker was deliberately stopped on timeout.
                # Windows wraps this as a plain TimeoutError and owns no worker.
                reason = 'status_timeout'
            else:
                reason = retry_reason(exc) if isinstance(exc, RuntimeError) else None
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
                    message={'engine_exit':'ComfyUI停止後の復旧中 / Recovering stopped ComfyUI',
                             'status_timeout':'応答待ち時間超過・ComfyUI再起動中 / Status timeout · restarting ComfyUI'
                             }.get(reason, 'GPUエラーで再起動中 / Restarting after GPU error'))
        self.record_phase('restarting')
        self.check_cancel()
        self.restart_backend()
        self.check_cancel()
        self.backend_used = True
        self.update(phase='generating',message='同じ設定で再試行中 / Retrying the same cut')
        self.record_phase('loading')
        try:
            return super().submit_and_wait(graph)
        except StatusTimeout:
            # Restore a usable worker even after the single retry is exhausted.
            if not self.owns_backend:
                raise
            self.check_cancel()
            self.update(phase='restarting',message='再試行がタイムアウト・復旧中 / Retry timed out · restoring ComfyUI')
            self.record_phase('restarting')
            self.restart_backend()
            raise
