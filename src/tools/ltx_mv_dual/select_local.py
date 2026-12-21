"""Local adapter for #11. Never start, stop, update or install into ComfyUI."""
from html import escape
from http.client import HTTPException
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode

from local_app import LocalApp, LocalRecorder, endpoint, folder_path, main
from dual_local import DualApp
from dual_engine import PROFILES
from ltx25_core import build_graph, output_video
from repair import RepairMixin, node
import repair
import reference
import local_environment as env
from upscale_profiles import LIVE_OUTPUTS
from select_policy import RuntimePolicy
from select_vocals import VocalMixin

HERE = Path(__file__).resolve().parent
TITLE = 'MV Clip 11 Local'
MIN_COMFY = (0, 37, 0)
MIN_COMFY_LABEL = '.'.join(map(str, MIN_COMFY))
repair.PerformanceRecorder = LocalRecorder


class ComfyLogs:
    """One short, bounded read on demand. Never take the generation lock for I/O."""
    def __init__(self, url, transport):
        self.url, self.transport = url, transport
        self.route = '/internal/logs/raw'
        self.lock = threading.Lock()
        self.next_read = 0
        self.cached = {'log_tail':'', 'log_status':'waiting'}
        self.last_error = None

    def fetch(self):
        try:
            with self.transport.open(self.url+self.route, timeout=0.75) as response:
                data = response.read(1024*1024+1)
        except HTTPError as exc:
            exc.close()
            if exc.code != 404 or self.route != '/internal/logs/raw':
                raise
            self.route = '/internal/logs'
            return self.fetch()
        if len(data)>1024*1024:
            raise ValueError('Oversized log response')
        payload = json.loads(data)
        if isinstance(payload, str):
            text = payload
        else:
            entries = payload['entries']
            if not isinstance(entries,list):
                raise ValueError('Invalid log response')
            text = ''.join(entry['m'] for entry in entries[-300:])
        return text[-14000:]

    def read(self, requested=True, error=None):
        # A persistent error on the status screen should not start background polling.
        fresh_error = bool(error) and error != self.last_error
        self.last_error = error
        if not requested and not fresh_error:
            return {}
        if not self.url:
            return {'log_tail':'', 'log_status':'offline'}
        if not self.lock.acquire(blocking=False):
            return self.cached
        try:
            if not fresh_error and time.monotonic()<self.next_read:
                return self.cached
            try:
                text = self.fetch()
                status = 'ok' if text.strip() else 'empty'
            except (OSError, HTTPException, ValueError, KeyError, TypeError, RecursionError):
                text, status = '', 'unavailable'
            self.cached = {'log_tail':text,'log_status':status}
            self.next_read = time.monotonic()+(8 if status=='unavailable' else 1.25)
            return self.cached
        finally:
            self.lock.release()


def check_comfy_version(stats):
    system = stats.get('system') if isinstance(stats, dict) else None
    version = system.get('comfyui_version') if isinstance(system, dict) else None
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:[+-][\w.-]+)?', str(version))
    if not match or tuple(map(int, match.groups())) < MIN_COMFY:
        raise ValueError(f'ComfyUI v{MIN_COMFY_LABEL} 以上が必要です / ComfyUI v{MIN_COMFY_LABEL}+ required'
                         f' · 検出 / Detected: {version or "不明 / unknown"}')
    return version


def generation_probe(tag, nodes):
    """Check the actual two-pass graph and portrait loaders without reading any media."""
    manifest, template = PROFILES[tag]
    graph = build_graph(template, manifest, dict(width=896, height=512, frames=24,
        generation_frames=25, mode='flf2v', guide_memory='LTX25ColabAddGuide' in nodes),
        'probe', '', 0, 'probe')
    # Silent inserts use an extra node that is absent from the song-guided graph.
    graph['empty_audio'] = node('LTXVEmptyLatentAudio')
    if tag == 'LTX25':
        graph['ref:loader'] = node('ComfyUILTX25MSRICLoRALoader', lora_name=reference.MSR)
        graph['ref:guide'] = node('ComfyUILTX25MSRMultiReferenceGuide')
    else:
        graph['ref:loader'] = node('LoraLoaderModelOnly', lora_name=reference.FACE)
        # Name the bundled node in fresh-install diagnostics. Accept an existing BFS installation.
        fallback = 'MVStudioBestFaceID' not in nodes and 'LTXIdentityOverlapConditioning' in nodes
        graph['ref:guide'] = node('LTXIdentityOverlapConditioning' if fallback else 'MVStudioBestFaceID')
        if 'MVStudioFaceIDCrop' not in nodes and not (reference.HERE/reference.YUNET).is_file():
            graph['ref:crop'] = node('MVStudioFaceIDCrop')
    return graph


def local_repair_graph(graph, job, upload):
    graph['input_clip'] = node('LoadVideo', file=upload)
    graph['5309'] = node('GetVideoComponents', video=['input_clip',0])
    if 'anchors' not in graph:
        save = graph.pop('5331')['inputs']
        graph['repaired'] = node('PreviewAny',source=save['repaired'])
        graph['fixed_video'] = node('CreateVideo',images=save['images'],fps=24.)
        graph['save_video'] = node('SaveVideo',video=['fixed_video',0],filename_prefix=job+'/fixed',format='mp4',
            **{'format.codec':'h264','format.codec.encoding':'re-encode','format.codec.encoding.crf':19.})
    return graph


def repair_probes(tag):
    dims = dict(width=896, height=512, count=24)
    opt = dict(engine=tag, interval=16, padding=.4, confidence=.6, prompt='', portrait='portrait.png',
               denoise=.6, strength=.8)
    for graph in (repair.redraw('probe',dims,opt), repair.motion('probe',dims,opt,2)):
        yield local_repair_graph(graph,'probe','source.mp4')


class Local11(VocalMixin, RuntimePolicy, RepairMixin, DualApp):
    offline = True
    only_project = ''
    english = False
    engines = requested = tuple(PROFILES)
    can_repair = request_repair = True
    skipped = ()

    def __init__(self, folder):
        super().__init__(folder)
        self.exit_guard = threading.Condition()
        self.exiting = False
        self.requests = 0
        self.comfy_logs = ComfyLogs(None, self.transport)
        self.selected_folder = str(self.drive_root) if self.config_file.exists() else ''
        if self.config_file.exists():
            config = json.loads(self.config_file.read_text('utf-8'))
            self.english = config.get('english',False)
            self.requested = tuple(config.get('engines', PROFILES))
            self.request_repair = config.get('repair',True)
        self.paths = env.local_paths()
        self.local_libraries = self.paths.get('demucs_packages')
        reference.HERE = self.paths.get('portrait_tools',HERE)

    def vocal_python(self):
        return sys.executable

    def vocal_model(self):
        return env.weight(self.paths,'demucs',self.drive_root)

    def upscale_model(self, quality='FHD'):
        return env.weight(self.paths,'upscale',self.drive_root, live=quality in LIVE_OUTPUTS)

    def upscale_folder(self, quality):
        return self.upscale_model(quality).parent

    def upscale_models(self):
        return dict(super().upscale_models(), ef=self.upscale_model().is_file())

    def upscale_env(self):
        return env.worker_env(self.paths,'upscale')

    def prepare_demucs(self,log):
        pass  # Use the preinstalled libraries in the isolated CPU worker.

    def validate_graph(self, graph, *, nodes=None):
        env.validate(graph,self.nodes if nodes is None else nodes)

    def inspect_environment(self, values):
        """No project required. A check must never change the connected server or a draft."""
        feature = values.get('feature','base')
        if feature in ('demucs','upscale'):
            if self.state['busy']:
                raise RuntimeError('処理完了後に確認してください / Wait for the active job')
            root = None
            if values.get('folder','').strip():
                selected = folder_path(values['folder'])
                root = selected.parent if (selected/'project.json').is_file() else selected
            return {feature:env.worker_rows(self.paths,feature,root)}
        report = {'app':env.base_rows(), 'app_python':sys.executable, 'setup_script':str(HERE/'setup_packages.py')}
        try:
            url = endpoint(values.get('url') or self.url)
            # Do not swap self.url, even briefly. A different project can be open.
            with self.transport.open(url+'/system_stats',timeout=10) as res:
                version = check_comfy_version(json.load(res))
            with self.transport.open(url+'/object_info',timeout=30) as res:
                nodes = json.load(res)
            if not isinstance(nodes,dict) or not nodes:
                raise ValueError('Invalid /object_info')
        except (ValueError,OSError) as exc:
            report['server'] = [('missing','ComfyUI',str(exc)[:260])]
            return report
        report['server'] = [('ok','ComfyUI',f'{version} · {url}')]
        guide = 'LTX25ColabAddGuide'
        report['extras'] = [('ok' if guide in nodes else 'optional',guide,'ltx25_colab_decode')]
        for tag in PROFILES:
            report[tag] = env.graph_rows(generation_probe(tag,nodes),nodes)
        # Group shared Qwen and repair nodes separately from the selected LTX.
        report['repair'] = []
        for g in repair_probes('LTX25'):
            for row in env.graph_rows(g,nodes):
                if row not in report['LTX25'] and row not in report['repair']:
                    report['repair'].append(row)
        return report

    def capabilities(self, nodes, requested, want_repair):
        engines, skipped = [], []
        for tag in requested:
            try:
                self.validate_graph(generation_probe(tag,nodes),nodes=nodes)
            except (ValueError, RuntimeError) as exc:
                skipped.append(f'{tag} · {exc}')
            else:
                engines.append(tag)
        if not engines:
            raise ValueError('使用できるエンジンがありません / No selected engine available\n'+'\n'.join(skipped))
        if want_repair:
            try:
                for graph in repair_probes(engines[0]):
                    self.validate_graph(graph,nodes=nodes)
            except (ValueError, RuntimeError) as exc:
                skipped.append(f'顔補修 / Face repair · {exc}')
                want_repair = False
        return tuple(engines), want_repair, skipped

    def connect(self, values):
        with self.lock:
            if self.state['busy'] or self.pending_save or self.repair_pending:
                raise RuntimeError('処理・保存が終わってから接続 / Finish the current task first')
            if self.active_prompt:
                self.require_idle()
                self.active_prompt = None
            selected = folder_path(values.get('folder',''))
            if not selected.is_dir():
                raise ValueError('作品または親フォルダーを指定 / Select an existing project or parent')
            single = (selected/'project.json').is_file()
            if not single and not any(p.is_dir() and (p/'project.json').is_file() for p in selected.iterdir()):
                raise ValueError('project.json が見つかりません / No project.json here or in subfolders')
            offline = values.get('offline') is True
            selection = values.get('engines',list(PROFILES))
            if not isinstance(selection,list) or not selection or any(tag not in tuple(PROFILES) for tag in selection):
                raise ValueError('LTXを1つ以上選択してください / Choose at least one LTX engine')
            requested = tuple(tag for tag in PROFILES if tag in selection)
            want_repair = values.get('repair',True) is True
            old = self.url
            self.url = endpoint(values.get('url') or old)
            try:
                try:
                    stats = {} if offline else self.api('/system_stats')
                    if not offline:
                        check_comfy_version(stats)
                    nodes = {} if offline else self.api('/object_info')
                except OSError as exc:
                    raise RuntimeError('ComfyUIを起動して接続先を確認してください / Start ComfyUI and check the URL: '
                                       + self.url) from exc
                engines, can_repair, skipped = ((requested, want_repair, []) if offline else
                                                self.capabilities(nodes, requested, want_repair))
                config = dict(folder=str(selected),url=self.url,english=values.get('language')=='en',
                              engines=requested, repair=want_repair)
                self.config_file.write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
            except Exception:
                self.url = old
                raise
            self.selected_folder = str(selected)
            self.only_project = selected.name if single else ''
            self.drive_root = selected.parent if single else selected
            self.offline, self.nodes, self.english = offline, nodes, config['english']
            self.comfy_logs = ComfyLogs(None if offline else self.url, self.transport)
            self.requested, self.request_repair = requested, want_repair
            self.engines, self.can_repair, self.skipped = engines, can_repair, skipped
            device = (stats.get('devices') or [{}])[0]
            system = stats.get('system',{})
            self.info = dict(local_app=TITLE, system=stats, endpoint=self.url, offline=offline,
                             gpu=device.get('name'), torch=system.get('pytorch_version'),
                             vram_gib=round(device.get('vram_total',0)/2**30,1) if device else None,
                             ram_gib=round(system.get('ram_total',0)/2**30,1) if system else None)
            self.pcm_cache = None
            self._verified_voice = None
            self.load_preferences()
            if old!=self.url:
                self.previous_engine = None
                self.backend_used = False
            self.ready = True
            self.update(phase='ready', error='', result=None, message='接続完了 / Connected')
            return config

    def default_engine(self, folder, change=None):
        if len(self.engines)==1:
            if change is not None:
                raise ValueError('単独接続中は作品標準を変更できません / Single-engine session')
            return self.engines[0]
        return super().default_engine(folder,change)

    def project(self,folder):
        if self.only_project and folder!=self.only_project:
            raise ValueError('選択中の作品と異なります / Project changed')
        return super().project(folder)

    def status_log(self, requested, error):
        return self.comfy_logs.read(requested, error)

    def dispatch(self,action,values=None):
        # A second tab can submit work while the first one is confirming exit.
        with self.exit_guard:
            if self.exiting:
                raise RuntimeError('終了処理中です / Generator is shutting down')
            if action=='local_shutdown':
                self.exiting = True
            else:
                self.requests += 1
        if action=='local_shutdown':
            try:
                with self.exit_guard:
                    if not self.exit_guard.wait_for(lambda: self.requests==0, timeout=2):
                        raise RuntimeError('操作完了後に再試行してください / Wait for current operations and try again')
                return self.prepare_exit(values or {})
            except Exception:
                with self.exit_guard:
                    self.exiting = False
                raise
        try:
            return self.local_dispatch(action,values)
        finally:
            with self.exit_guard:
                self.requests -= 1
                if self.exiting:
                    self.exit_guard.notify_all()

    def prepare_exit(self, values):
        if values.get('confirm') is not True or type(values.get('release')) is not bool:
            raise ValueError('終了を確認してください / Confirm shutdown')
        with self.lock:
            if self.state['busy'] or self.pending_save or self.repair_pending:
                raise RuntimeError('処理・保存を完了してから終了してください / Finish processing and saving first')
            if values['release'] and (not self.manual_model_release or values.get('endpoint')!=self.url):
                raise ValueError('接続先を確認してください / Check the current ComfyUI connection')
        if values['release']:
            self.release_models(on_exit=True)
        return dict(shutdown=True)

    def local_dispatch(self,action,values):
        if action=='local_check':
            return self.inspect_environment(values or {})
        if action=='connect':
            return self.connect(values or {})
        if action=='pick_folder':
            return self.pick_folder(values or {})
        if not self.ready:
            raise RuntimeError('フォルダーを開いてください / Open a folder first')
        if action=='logs':
            log = self.comfy_logs.read()
            reply = {'text':log['log_tail'],'log_status':log['log_status']}
            self.attach_recoveries(reply)
            return reply
        if action=='upscale' and not self.upscale_model(values.get('quality')).is_file():
            raise ValueError('環境チェックでモデルの場所を確認 / Check the model location: '+str(self.upscale_model(values.get('quality'))))
        if action=='mv_projects' and self.only_project:
            _, plan = self.project(self.only_project)
            return [dict(folder=self.only_project,title=plan['title'])]
        if self.offline and action in ('mv_generate','repair','repair_retry','generate','restart'):
            raise RuntimeError('生成・顔補修にはComfyUIに接続してください / Connect to ComfyUI first')
        if action in ('mv_generate','repair','repair_retry'):
            with self.lock:
                if action.startswith('repair') and not self.can_repair:
                    raise ValueError('接続設定で顔補修を確認 / Check face repair in Connection')
                if action!='repair_retry':
                    engine = (values or {}).get('engine','inherit')
                    if engine=='inherit' and action=='mv_generate':
                        engine = self.default_engine(values['mv_context']['folder'])
                    if engine not in self.engines:
                        raise ValueError('接続設定でエンジンを確認 / Check the engine in Connection')
                return super().dispatch(action, values)
        return super().dispatch(action, values)

    @property
    def manual_model_release(self):
        return self.ready and not self.offline

    def restart_block_reason(self):
        if self.repair_pending:
            return '補修の保存を再試行 / Retry saving the repaired take first'
        return super().restart_block_reason()

    def start_backend(self, **kwargs):
        # Repair cleanup must never launch a managed Colab server on Windows.
        self.backend_used = True

    def restart_backend(self):
        # For local inference an idle-server memory release replaces a restart.
        self.release_models()

    def release_models(self, *, on_exit=False):
        # Cancellation can still be set after the previous generation.
        if not on_exit:
            self.check_cancel()
        self.require_idle()
        if not on_exit:
            self.update(message='モデルを解放中 / Releasing models')
        self.request_backend('/free',dict(unload_models=True,free_memory=True))
        deadline = time.monotonic()+90
        while True:
            if not on_exit:
                self.check_cancel()
            time.sleep(.5)
            if self.gpu_stats()['torch_mib'] < 1024:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError('モデル解放を確認できません / Check ComfyUI memory')
        self.backend_used = False

    def prepare_generation_backend(self,plan,directory):
        self.restart_backend()
        return True

    def submit_and_wait(self, graph):
        self.previous_engine = self.generation_tag
        self.backend_used = True
        for n in graph.values():
            if n['class_type']=='LTX25ColabAddGuide':
                fields = self.nodes.get(n['class_type'],{}).get('input',{})
                if not any('safe_reserve' in group for group in fields.values() if isinstance(group,dict)):
                    n['inputs'].pop('safe_reserve',None)
        return super().submit_and_wait(graph)

    def repair_passes(self,opt,folder):
        self.last_job = folder
        return super().repair_passes(opt,folder)

    def submit_repair(self,graph):
        """Use the server's native video I/O. Keep source audio outside ComfyUI."""
        job = self.last_job.name
        self.check_cancel()
        self.require_idle()
        self.backend_used = True
        source = self.last_job/'source.mp4'
        upload = self.upload_input(source,'mv11_local/'+job)
        local_repair_graph(graph, job, upload)
        if 'anchors' in graph:
            result = LocalApp.submit_and_wait(self,graph)
            dest = self.backend_output/job
            dest.mkdir(exist_ok=True)
            for item in result['outputs']['anchors']['images']:
                self.check_cancel()
                name = item['filename']
                if (item['subfolder']!=job or item['type']!='output' or
                        Path(name).name!=name or not name.endswith('.png')):
                    raise ValueError('Unexpected anchor file')
                query = urlencode({k:item[k] for k in ('filename','subfolder','type')})
                with self.transport.open(self.url+'/view?'+query,timeout=60) as src,(dest/name).open('xb') as out:
                    shutil.copyfileobj(src,out)
            return result
        result = LocalApp.submit_and_wait(self,graph)
        video = output_video(result,self.backend_output)
        try:
            if int(result['outputs']['repaired']['text'][0]) < 1:
                raise ValueError('補修できる顔がありません / No repairable face')
            subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',video,'-i',source,'-map','0:v:0',
                            '-map','1:a:0?','-c','copy',self.last_job/'fixed.mp4'],check=True,timeout=120)
        finally:
            video.unlink(missing_ok=True)
        return result


def local_page(app,token):
    form = ''
    if app.ready:
        cfg = dict(engines=app.engines,repair=app.can_repair,settings=app.settings_info(),
                   srModels=app.upscale_models(),
                   manualRestart=app.manual_model_release,
                   guideNode=app.offline or 'LTX25ColabAddGuide' in app.nodes,
                   english=app.english,offline=app.offline)
        form = (HERE/'engine/form.html').read_text('utf-8').replace('__SESSION_11__',json.dumps(cfg))
    html = (HERE/'local_connect.html').read_text('utf-8')
    active = ' + '.join('LTX 2.'+tag[-1] for tag in app.engines) if app.ready else ''
    return (html.replace('__TOKEN__',json.dumps(token)).replace('__LANG__','en' if app.english else 'ja')
            .replace('__LTX25__','checked' if 'LTX25' in app.requested else '')
            .replace('__LTX23__','checked' if 'LTX23' in app.requested else '')
            .replace('__REPAIR__','checked' if app.request_repair else '')
            .replace('__MIN_COMFY__',MIN_COMFY_LABEL)
            .replace('__RELEASE_URL__',escape(app.url) if app.manual_model_release else '')
            .replace('__ACTIVE__',active).replace('__SKIPPED__',escape('\n'.join(app.skipped)))
            .replace('__OPEN__','' if app.ready else 'open').replace('__SERVER__',escape(app.url))
            .replace('__MODE__','' if not app.ready else ' · UI' if app.offline else ' · ComfyUI')
            .replace('__FORM__',form).replace('__FOLDER__',escape(app.selected_folder))).encode('utf-8')


if __name__=='__main__':
    main(Local11,local_page,expected_title=TITLE)
