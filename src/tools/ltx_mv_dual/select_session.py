"""GPU #11. Select weights and nodes together. No project writes during setup."""
from pathlib import Path
import shutil
import threading
import time

import drive_models
from colab_app import DualColabApp
from dual_engine import PROFILES
from ltx25_runtime import log_tail
from drive_transfer import RESERVE, snapshot
from reference_files import LORAS, NODES, NODE_DIR, MSR_DIR, FACE_DIR
from repair_files import QWEN, REPAIR_DIR, REPAIR_EXTRA
from select_progress import Panel
from select_policy import RuntimePolicy
from select_vocals import VocalMixin

ENGINES = {'LTX25': (MSR_DIR, LORAS[0]), 'LTX23': (FACE_DIR, LORAS[1])}


def manifest_for(engines, repair):
    if not engines or not set(engines) <= ENGINES.keys():
        raise ValueError('LTX を1つ以上選んでください / Select at least one LTX engine')
    files = [dict(s, role=tag+' '+s['role']) for tag in engines for s in PROFILES[tag][0]['files']]
    files.extend(dict(ENGINES[tag][1]) for tag in engines)
    if repair:
        files.extend(dict(s) for s in QWEN)
    if len({(s['folder'], s['name']) for s in files}) != len(files):
        raise ValueError('Duplicate model destination')
    return {'files': files}


def selection_label(engines, repair):
    names = ' + '.join('LTX 2.'+tag[-1] for tag in engines)
    return (names+' + 顔補修', names+' + Face repair') if repair else names


def check_nodes(info, engines):
    nodes = set()
    for tag in engines:
        if tag == 'LTX25':
            loader = 'ComfyUILTX25MSRICLoRALoader'
            nodes.update((loader, 'ComfyUILTX25MSRMultiReferenceGuide'))
        else:
            loader = 'LoraLoaderModelOnly'
            nodes.update((loader, 'MVStudioFaceIDCrop', 'MVStudioBestFaceID'))
        if nodes - info.keys():
            raise RuntimeError('参照ノード不足 / Missing reference nodes: '+str(sorted(nodes-info.keys())))
        combo = info[loader]['input']['required']['lora_name']
        names = combo[0] if isinstance(combo[0], list) else combo[1].get('options', [])
        if ENGINES[tag][1]['name'] not in names:
            raise RuntimeError(tag+' · CPU 10で人物参照モデルを確認 / Check the LoRA in CPU 10')
    return frozenset(nodes)


class SelectionLoader(drive_models.ModelLoader):
    def __init__(self, app, engines, repair, fast):
        manifest = manifest_for(engines, repair)
        super().__init__(app, manifest, fast)
        self.engines, self.repair = engines, repair
        selection = selection_label(engines, repair)
        self.panel = Panel(app.loader_language, selection, manifest['files'], fast, app.callback_name+'.language')
        self.cancel = threading.Event()
        self.cached = {}
        self.credentials = None
        self.previous = getattr(app, 'model_loader', None)
        if self.previous:
            self.cache = self.previous.cache
            self.cached = self.previous.cached

    def select_installed(self):
        # Probe only requested groups, before authorization or stopping a live backend.
        # Keep the same size/mtime snapshots for the later integrity checks.
        skipped = []
        def available(label, weights, extras):
            sources = {}
            for spec in [*weights, *extras]:
                path = self.drive/spec['folder']/spec['name']
                try:
                    stamp = snapshot(path)
                    if path.is_file() and stamp[0]==spec['bytes']:
                        sources[path] = stamp
                        continue
                    issue = ('サイズ不一致', 'Size mismatch')
                except FileNotFoundError:
                    issue = ('未配置', 'Missing')
                skipped.append(label)
                self.panel.log(tuple(f"{label[k]} · {issue[k]} · {spec['folder']}/{spec['name']}" for k in (0,1)))
                return False
            for spec in weights:
                path = self.drive/spec['folder']/spec['name']
                self.sources[path] = sources[path]
            return True

        engines = []
        for tag in self.engines:
            name = selection_label((tag,), False)
            nodes = [s for s in NODES if Path(s['folder']).relative_to(NODE_DIR).parts[0]==ENGINES[tag][0]]
            if available((name,name), manifest_for((tag,), False)['files'], nodes):
                engines.append(tag)
        if not engines:
            self.panel.failure = (
                '選択したLTXのファイルが揃っていません。①で配置済みのLTXを選ぶか、CPU版10で不足分を取得してください。',
                'No selected LTX engine is complete. Select an installed engine in ① or prepare it in CPU 10.')
            self.panel.log(self.panel.failure)
            self.panel.show()
            return False
        self.engines = tuple(engines)
        self.repair = self.repair and available(('顔補修','Face repair'), QWEN, REPAIR_EXTRA)
        self.signature = (self.engines, self.repair, self.enabled)
        self.ref_dirs = [ENGINES[tag][0] for tag in self.engines]
        self.nodes = self.ref_dirs + ([REPAIR_DIR] if self.repair else [])
        if skipped:
            specs = manifest_for(self.engines, self.repair)['files']
            self.groups.clear()
            for spec in specs:
                self.groups.setdefault(spec['folder'], []).append(spec)
            self.panel.selection = selection_label(self.engines, self.repair)
            self.panel.specs = specs
            self.panel.total = sum(s['bytes'] for s in specs)
            self.panel.omitted = (
                'ファイル不足で今回は無効 · '+'、'.join(name[0] for name in skipped)+'。追加するにはCPU版10で確認してください。',
                'Incomplete and disabled · '+', '.join(name[1] for name in skipped)+'. Check CPU 10 to add them.')
            self.panel.show()
        return True

    def scan_cache(self):
        if not self.enabled:
            return
        for folder, specs in self.groups.items():
            reused = {}
            for s in specs:
                dest = self.cache/folder/s['name']
                origin = self.sources[self.drive/folder/s['name']]
                record = self.cached.get(dest)
                if record and record[0] == origin and dest.is_file() and snapshot(dest)==record[1]:
                    reused[dest] = record[1]
                    self.panel.complete(s, reused=True)
            if len(reused)==len(specs):
                self.local[folder] = reused

    def fallback(self, reason, message):
        self.reason = reason
        ja, en = message.split(' / ', 1)
        self.panel.warn((ja+'。未転送のグループはDriveから直接読み込みます。',
                         en+'. Remaining groups will use Drive directly.'))

    def transfer(self, credentials, stop):
        # Only a whole ComfyUI category can change location. Keep independently
        # verified files for later additions, never expose a partial category.
        for folder, specs in self.groups.items():
            if folder in self.local:
                continue
            complete = {}
            try:
                for spec in specs:
                    if stop.is_set():
                        return
                    dest = self.cache/folder/spec['name']
                    origin = self.sources[self.drive/folder/spec['name']]
                    record = self.cached.get(dest)
                    if not (record and record[0]==origin and dest.is_file() and snapshot(dest)==record[1]):
                        if shutil.disk_usage(self.root).free < RESERVE + spec['bytes']:
                            self.fallback('space', '一時ディスクの空き不足 / Low temporary disk space')
                            return
                        self.panel.begin(spec)
                        self.stage(credentials, folder, spec, stop)
                        self.cached[dest] = (origin, snapshot(dest))
                        self.panel.complete(spec)
                    complete[dest] = self.cached[dest][1]
                self.local[folder] = complete
            except Exception as exc:
                self.fallback('transfer/'+folder, f'{folder} の転送・検証失敗 / Transfer failed ({folder}, {type(exc).__name__})')
                return

    def describe(self):
        with self.panel.lock:
            self.panel.done = sum(s['bytes'] for k, group in self.groups.items() if k in self.local for s in group)
            self.panel.current = None
            self.panel.bytes = 0
            self.panel.activity = ('参照先を確認済み','Locations checked')
        for folder in self.groups:
            self.panel.log(folder + ('  →  Local' if folder in self.local else '  →  Drive'))

    def connect(self, app, gpu, ram, started):
        panel = self.panel
        panel.phase('選択したファイルを確認 / Checking selected files')
        panel.show()
        if not self.select_installed():
            return
        self.scan_cache()
        old, self.previous = self.previous, None
        if (old and not old.reason and old.signature == self.signature and
                app.ready and app.process and app.process.poll() is None):
            old.confirm()
            self.local = old.local
            self.describe()
            old.panel = panel
            panel.phase('既存の環境を再利用 / Reusing active session')
            return
        if self.enabled and len(self.local)<len(self.groups):
            if not self.drive.is_relative_to(drive_models.MY_DRIVE):
                self.fallback('path', 'マイドライブ外の保存先 / Outside My Drive')
            else:
                panel.phase('Drive と同じアカウントで追加認証 / Authorize with the same Drive account')
                panel.show()
                try:
                    self.credentials = drive_models.authorize()
                except Exception:
                    self.fallback('auth', '追加認証未完了 / Authorization unavailable')
        try:
            if app.process is not None:
                app.stop_backend()
            app.model_loader = self
            app.previous_engine = None
            app.ready = False
            panel.phase('環境を確認 / Checking runtime')
            panel.monitor(lambda: app.start_selected(self, gpu, ram, started), self.cancel)
        finally:
            self.credentials = None

    def prepare(self, install):
        def setup():
            versions = install()
            self.panel.phase('環境構築完了 / Environment installed')
            return versions
        return super().prepare(setup)


def oom_kill_count():
    """System-wide counter. A change alone does not identify the victim."""
    try:
        with open('/proc/vmstat', encoding='ascii') as stats:
            for line in stats:
                if line.startswith('oom_kill '):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


class SelectApp(VocalMixin, RuntimePolicy, DualColabApp):
    owns_backend = True
    model_tag = 'MV_GENERATOR_1_0_0'
    loader_language = 'ja'
    setup_complete = False
    _expected_stop = None
    _last_exit = None
    _oom_baseline = None

    def engine_exited(self):
        # ready covers setup, not liveness. Never treat an orderly stop
        # (cancel, FLF2V, engine change, shutdown) as an inference crash.
        proc = self.process
        if not self.setup_complete or proc is None or proc is self._expected_stop:
            return False
        code = proc.poll()
        if code is None:
            return False
        if self._last_exit is None or self._last_exit['pid'] != proc.pid:
            self._last_exit = dict(pid=proc.pid, exit_code=code, oom_kill=oom_kill_count(),
                                   time=int(time.time()))
        return True

    def stop_backend(self):
        # start_backend truncates the log on retry and between repair passes.
        trace = self.cuda_recoveries
        if trace.active:
            trace.before_restart = (*trace.before_restart, *trace.parse(log_tail(self.log)))[-256:]
        # Remember unexpected deaths before start_backend replaces the Popen.
        if not self.engine_exited():
            self._expected_stop = self.process
        super().stop_backend()

    def engine_status(self):
        with self.lock:
            stopped = self.engine_exited()
            proc = self.process
            code = proc.poll() if proc is not None else None
            return dict(pid=proc.pid if proc is not None else None, exit_code=code,
                        stopped=stopped, last_exit=self._last_exit,
                        oom_kill=oom_kill_count(), oom_kill_start=self._oom_baseline)

    @property
    def engines(self):
        return self.model_loader.engines

    def set_loader_language(self, language):
        if language in ('ja','en'):
            self.loader_language = language

    def configure(self, engines, repair, fast):
        from google.colab import output
        if self.state['busy'] or self.pending_save or self.repair_pending or self.state['phase']=='finished':
            raise RuntimeError('処理と保存が完了した有効なランタイムで実行してください / Wait for jobs and saves in an active runtime')
        loader = SelectionLoader(self, engines, repair, fast)
        self.setup_complete = False
        panel = loader.panel
        output.register_callback(panel.callback, self.set_loader_language)
        try:
            self.initialize(model_loader=loader)
            if panel.failure or not self.ready:  # No selected engine available, or T4 released.
                return
            self.load_preferences()
            if self._oom_baseline is None:
                self._oom_baseline = oom_kill_count()
            panel.finished = True
            panel.show()
            self.setup_complete = True
        except BaseException as exc:
            panel.failure = (str(exc).splitlines() or [type(exc).__name__])[0][:280]
            panel.log(str(exc)[-2500:])
            panel.show()
            raise

    def default_engine(self, folder, change=None):
        if len(self.engines)==1:
            # Inherited cuts follow this session. Never overwrite the saved project default.
            if change is not None:
                raise ValueError('単独起動中は作品標準を変更できません / Single-engine session')
            return self.engines[0]
        return super().default_engine(folder, change)

    def dispatch(self, action, values=None):
        v = values or {}
        if action in ('mv_generate','repair','repair_retry'):
            if action.startswith('repair') and not self.model_loader.repair:
                raise ValueError('①で顔補修を追加してください / Enable face repair in ①')
            if action!='repair_retry':
                engine = v.get('engine','inherit')
                if engine=='inherit':
                    engine = self.default_engine(v['mv_context']['folder'])
                if engine not in self.engines:
                    raise ValueError('①でエンジンを追加してください / Enable this engine in ①')
        reply = super().dispatch(action, values)
        if action == 'status':
            reply['backend'] = self.engine_status()
        return reply
