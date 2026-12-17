"""Local transport for the unmodified Colab generation core and form."""
import argparse
import copy
import ctypes
import html
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'engine'))
import ltx25_runtime as runtime
from ltx25_metrics import PerformanceRecorder

MODEL_TAG = runtime.MANIFEST.get('model', 'LTX25')
STUDIO_TITLE = {'LTX23': 'LTX 2.3', 'LTX25': 'LTX 2.5'}[MODEL_TAG] + ' Local Studio'


def endpoint(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost')
            or parsed.username or parsed.password or parsed.path not in ('', '/')
            or parsed.query or parsed.fragment):
        raise ValueError('このPCのComfyUI URLを指定 / Use http://127.0.0.1:port')
    return f'http://127.0.0.1:{parsed.port or 80}'


def folder_path(value):
    text = str(value).strip()
    if text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    if not text or '"' in text:
        raise ValueError('フォルダーパスの引用符を確認してください / Check the quotes around the folder path')
    return Path(text).expanduser().resolve()


def memory_sample(gpu_reader=None):
    result = {'gpu_used_mib': None, 'ram_used_mib': None, 'ram_source': None}
    if os.name == 'nt':
        class Memory(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (key, ctypes.c_ulonglong) for key in ('total', 'available', 'page', 'freepage', 'virtual', 'freevirtual', 'extended')]
        memory = Memory(); memory.length = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            result.update(ram_used_mib=(memory.total-memory.available)/1024**2, ram_source='windows_physical_memory')
    if gpu_reader is not None:
        result['gpu_used_mib'] = gpu_reader()
        return result
    try:
        p = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=2, creationflags=0x08000000 if os.name == 'nt' else 0)
        if p.returncode == 0:
            result['gpu_used_mib'] = sum(float(x) for x in p.stdout.splitlines() if x.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return result


class LocalRecorder(PerformanceRecorder):
    def __init__(self):
        reader = getattr(runtime, 'fast_gpu_reader', None)
        if reader is None:
            super().__init__(probe=memory_sample)
        else:
            super().__init__(probe=lambda: memory_sample(reader), interval=0.05)

    def snapshot(self):
        result = super().snapshot()
        result.update(scope='Input preparation through local MP4; excludes ZIP and final folder copy',
                      memory_scope='Sampled GPU usage across all devices and Windows physical memory usage')
        return result


runtime.PerformanceRecorder = LocalRecorder


class LocalApp(runtime.ColabApp):
    # Only adapters implementing a safe, idle-only restart_backend may opt in.
    manual_model_release = False

    def __init__(self, folder):
        folder = Path(folder).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        super().__init__(root=folder / 'session', drive_root=folder / 'saved')
        self.config_file = folder / 'config.json'
        self.url = 'http://127.0.0.1:8189'
        self.nodes = {}
        self.active_prompt = None
        for path in (self.root, self.input_root, self.backend_output):
            path.mkdir(parents=True, exist_ok=True)
        if self.config_file.exists():
            config = json.loads(self.config_file.read_text('utf-8'))
            self.url = endpoint(config['url'])
            self.drive_root = Path(config['folder']).resolve()

    def api(self, route, payload=None, timeout=30):
        if route == '/free':
            return {}  # Do not flush a shared, externally owned engine.
        return self.request_backend(route, payload, timeout)

    def request_backend(self, route, payload=None, timeout=30):
        data = None if payload is None else json.dumps(payload).encode('utf-8')
        with self.transport.open(Request(self.url + route, data=data,
                headers={'Content-Type': 'application/json'}), timeout=timeout) as response:
            body = response.read()
            return json.loads(body) if body else {}

    def connect(self, values):
        with self.lock:
            if self.state['busy'] or self.pending_save:
                raise RuntimeError('処理・保存が終わってから接続 / Finish the current operation first')
            if self.active_prompt:
                queue = self.api('/queue', timeout=10)
                if any(x[1] == self.active_prompt for x in queue.get('queue_running', [])+queue.get('queue_pending', [])):
                    raise RuntimeError('前の生成が実行中です / Previous generation is still running')
                self.active_prompt = None
            url = endpoint(values.get('url', self.url))
            folder = folder_path(values.get('folder') or self.drive_root)
            self.ready = False
            self.url = url
            self.nodes = self.api('/object_info', timeout=10)
            self.info = {'local_app': '0.1.2', 'colab_core': runtime.MANIFEST['version'],
                         'endpoint': url, 'system': self.api('/system_stats', timeout=10),
                         'model_integrity_check': 'not performed'}
            (folder / 'output').mkdir(parents=True, exist_ok=True)
            self.drive_root = folder
            self.config_file.write_text(json.dumps({'url': url, 'folder': str(folder)}, ensure_ascii=False, indent=2), encoding='utf-8')
            self.ready = True
            self.update(phase='ready', error='', message='接続完了 / Connected')
            return {'url': url, 'folder': str(folder), 'guide': 'LTX25ColabAddGuide' in self.nodes,
                    'tiled': 'LTX25ColabTiledDecode' in self.nodes}

    def prepare_generation_backend(self, plan, directory):
        self.check_cancel()
        return False

    def restart_block_reason(self):
        if self.manual_model_release:
            return super().restart_block_reason()
        return '起動済みComfyUIを使用 / Using an externally started ComfyUI'

    def stop_backend(self):
        pass

    def dispatch(self, action, values=None):
        if action == 'connect':
            return self.connect(values or {})
        if action == 'configuration':
            return {'url': self.url, 'folder': str(self.drive_root)}
        if action == 'finish' or (action == 'restart' and not self.manual_model_release):
            raise ValueError('ComfyUIはこの画面から終了しません / ComfyUI is externally managed')
        if action in ('generate', 'preview') and not self.ready:
            raise RuntimeError('上部の「接続」を押してください / Connect first')
        return super().dispatch(action, values)

    def validate_graph(self, graph, *, nodes=None):
        nodes = self.nodes if nodes is None else nodes
        missing = sorted({n['class_type'] for n in graph.values()} - nodes.keys())
        if missing:
            raise RuntimeError('不足ノード / Missing nodes: ' + ', '.join(missing) +
                '\n同梱READMEのノード準備を確認 / See README for node setup')
        for node in graph.values():
            spec = nodes[node['class_type']].get('input', {})
            for key, definition in {**spec.get('required', {}), **spec.get('optional', {})}.items():
                value = node['inputs'].get(key)
                if not isinstance(value, str) or not value.endswith('.safetensors'):
                    continue
                options = definition[0] if isinstance(definition[0], list) else (
                    definition[1].get('options') if len(definition) > 1 and isinstance(definition[1], dict) else None)
                if options is not None and value not in options:
                    raise ValueError('モデルが見つかりません / Missing model: ' + value)

    def upload_input(self, path, subfolder):
        boundary = secrets.token_hex(20)
        fields = ''.join(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
                         for key, value in [('type', 'input'), ('subfolder', subfolder), ('overwrite', 'false')])
        body = (fields + f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{path.name}"\r\n'
                'Content-Type: application/octet-stream\r\n\r\n').encode() + path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
        with self.transport.open(Request(self.url+'/upload/image', data=body,
                headers={'Content-Type': 'multipart/form-data; boundary='+boundary}), timeout=120) as response:
            result = json.load(response)
        return '/'.join(filter(None, (result.get('subfolder'), result['name'])))

    def submit_and_wait(self, graph):
        import websocket
        self.validate_graph(graph)
        queue = self.api('/queue')
        if queue.get('queue_running') or queue.get('queue_pending'):
            raise RuntimeError('ComfyUIの他の処理が終了してから生成 / Wait for ComfyUI to become idle')
        graph = copy.deepcopy(graph)
        subfolder = getattr(self, 'model_tag', MODEL_TAG).lower() + '_local/' + self.last_job.name
        uploaded = {}
        for node in graph.values():
            field = {'LoadImage': 'image', 'LoadAudio': 'audio'}.get(node['class_type'])
            if field:
                self.check_cancel()
                original = node['inputs'][field]
                filename = original.rsplit('/', 1)[-1]
                if filename not in uploaded:
                    uploaded[filename] = self.upload_input(self.last_job / filename, subfolder)
                node['inputs'][field] = uploaded[filename]
        (self.last_job / 'workflow.api.json').write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding='utf-8')
        client = secrets.token_hex(16)
        connection = websocket.create_connection(self.url.replace('http:', 'ws:')+'/ws?clientId='+client,
                                                   timeout=2, http_no_proxy=['127.0.0.1', 'localhost'])
        prompt_id = None
        cancelled = False
        try:
            self.check_cancel()
            reply = self.api('/prompt', {'prompt': graph, 'client_id': client}, timeout=120)
            prompt_id = reply.get('prompt_id')
            if not prompt_id or reply.get('node_errors'):
                raise RuntimeError('Workflow rejected: '+json.dumps(reply, ensure_ascii=False))
            self.active_prompt = prompt_id
            phases = {'271:216': 'text', '231': 'text', '218:206': 'pass1', '219:192': 'upscale',
                      '219:207': 'pass2', '936': 'decode', 'save_video': 'encode'}
            last_history = 0
            while True:
                if self.cancel.is_set() and not cancelled:
                    cancelled = True
                    self.api('/queue', {'delete': [prompt_id]})
                    self.update(message='中止を受付。実行中の場合は完了を待ちます / Cancel requested; waiting for any running job')
                try:
                    raw = connection.recv()
                    if not raw:
                        raise ConnectionError('ComfyUIとの接続が切れました / ComfyUI disconnected')
                    if isinstance(raw, str):
                        message = json.loads(raw); data = message.get('data', {})
                        if data.get('prompt_id') == prompt_id:
                            if message['type'] == 'executing' and data.get('node') in phases:
                                phase = phases[data['node']]; self.record_phase(phase)
                                if not cancelled: self.update(message=phase)
                            elif message['type'] == 'progress' and not cancelled:
                                self.update(message=f"Processing · {data.get('value')} / {data.get('max')}")
                except websocket.WebSocketTimeoutException:
                    pass
                if time.monotonic()-last_history < 2:
                    continue
                last_history = time.monotonic()
                history = self.api('/history/'+prompt_id).get(prompt_id)
                if history:
                    self.active_prompt = None
                    if cancelled: raise InterruptedError('生成を中止しました / Cancelled')
                    if history['status'].get('status_str') == 'error':
                        raise RuntimeError(runtime.execution_error_message(history['status']))
                    if not history['status'].get('completed'): continue
                    return self.fetch_outputs(history)
                if cancelled:
                    q = self.api('/queue')
                    if not any(x[1] == prompt_id for x in q.get('queue_running', [])+q.get('queue_pending', [])):
                        self.active_prompt = None
                        raise InterruptedError('生成を中止しました / Cancelled')
        finally:
            connection.close()

    def fetch_outputs(self, history):
        history = copy.deepcopy(history)
        for output in history.get('outputs', {}).values():
            for values in output.values():
                if not isinstance(values, list): continue
                for item in values:
                    if not isinstance(item, dict) or not str(item.get('filename', '')).endswith('.mp4'): continue
                    target = self.backend_output / (secrets.token_hex(12)+'.mp4')
                    query = urlencode({k: item.get(k, '') for k in ('filename', 'subfolder', 'type')})
                    with self.transport.open(self.url+'/view?'+query, timeout=120) as response, target.open('wb') as stream:
                        shutil.copyfileobj(response, stream)
                    item.update(filename=target.name, subfolder='', type='output')
        return history

    def work(self, action, values):
        if self.active_prompt:
            self.update(busy=False, phase='error', error='接続断後のComfyUIキューを確認してください / Check the ComfyUI queue after disconnection')
            return
        super().work(action, values)


def page(app, token, *, title=STUDIO_TITLE, folder_label='保存先 / Save folder', form_script='', browse_folder=False):
    form = (HERE/'engine/form.html').read_text('utf-8')
    form = form.replace('/content/drive/MyDrive/', 'C:/').replace('Colab', 'Local').replace('Drive', 'PC')
    overrides = """Object.assign(text.ja,{intro:'画像・音源から動画を作成 · Local 0.1.2 · 24fps · 8＋3ステップ',longModeHelp:'最大30秒。長い動画ほどメモリと生成時間が必要です。',footer:'結果は指定したPCフォルダーへ自動保存されます。',uploadRecovery:'接続を確認してください。大きい素材はPCのパスでも指定できます。',performanceHelp:'約2秒ごとの観測最大値。GPUは全デバイス合計、RAMはWindows全体の物理メモリ使用量です。'});
Object.assign(text.en,{intro:'Image/audio to video · Local 0.1.2 · 24 fps · 8 + 3 steps',longModeHelp:'Up to 30 seconds. Longer clips need more memory and time.',footer:'Results are saved to your selected PC folder.',uploadRecovery:'Check the connection. Large inputs can also use a local path.',performanceHelp:'Sampled maxima at approximately 2-second intervals. GPU sums all devices; RAM measures Windows physical memory use.'});"""
    form = form.replace("let language = 'ja'", overrides+"\n  let language = 'ja'")
    form = form.replace('  localize(); poll();', form_script + '\n  localize(); poll();')
    transport = """<script>window.ltx25TestTransport=async(action,values)=>{const r=await fetch('/dispatch',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':TOKEN},body:JSON.stringify({action,values})});return r.json()};</script>""".replace('TOKEN', json.dumps(token))
    folder_input = f'<input id="saveFolder" value="{html.escape(str(app.drive_root), quote=True)}">'
    if browse_folder:
        folder_input = ('<div class="folder-input">' + folder_input +
                        '<button id="browseFolder" type="button">フォルダーを開く</button></div>')
    settings = '''<section class="connection"><b>APP_TITLE</b><label>ComfyUI URL <input id="serverUrl" value="URL"></label><label for="saveFolder">FOLDER_LABEL</label>FOLDER_INPUT<button id="connectLocal">接続 / Connect</button><span id="connectionStatus"></span><p>中止は実行中のジョブの完了を待ちます / Cancelling waits for an already-running job.</p></section>'''.replace('URL"', html.escape(app.url, quote=True)+'"').replace('FOLDER_LABEL', html.escape(folder_label)).replace('APP_TITLE', html.escape(title)).replace('FOLDER_INPUT', folder_input)
    connect_script = '''<script>
const connectButton=document.getElementById('connectLocal');
connectButton.onclick=async()=>{connectButton.disabled=true;const status=document.getElementById('connectionStatus');status.textContent='接続中 / Connecting';try{const r=await window.ltx25TestTransport('connect',{url:document.getElementById('serverUrl').value,folder:document.getElementById('saveFolder').value,draft:window.ltx25ConnectionDraft?.()});if(!r.ok)throw Error(r.error);status.textContent='接続完了 / Connected';for(const [id,key]of [['guideMemory','guide'],['tiled','tiled']]){if(!r.value[key]){document.getElementById(id).checked=false;}}window.dispatchEvent(new CustomEvent('ltx25-connected',{detail:r.value}));}catch(e){status.textContent=e.message;}finally{connectButton.disabled=false;}};
</script>'''
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+html.escape(title)+'</title><style>body{background:#10141c;color:#e7edf7;font:15px system-ui;margin:20px}.connection{max-width:1080px;margin:auto auto 20px;padding:18px;border:1px solid #344052;border-radius:12px}.connection label{display:block;margin:12px 0}.connection input{background:#1b2533;color:inherit;border:1px solid #566174;padding:8px;width:90%}.connection button{padding:10px}.folder-input{display:flex;align-items:center;gap:8px;margin-bottom:12px;flex-wrap:wrap}.folder-input input{flex:1 1 240px;min-width:0}#restart,#restartHelp,#finish{display:none!important}</style></head><body>'+settings+transport+form+connect_script+'</body></html>').encode('utf-8')


def serve(app, port=0, open_browser=True, render_page=page):
    token = secrets.token_hex(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def allowed(self):
            return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')
        def send(self, body, status=200, mime='application/json'):
            self.send_response(status); self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control','no-store')
            self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if not self.allowed(): self.send(b'Forbidden',403); return
            if self.path == '/': self.send(render_page(app, token),mime='text/html; charset=utf-8')
            elif self.path == '/favicon.ico': self.send(b'',204)
            else: self.send(b'Not found',404)
        def do_POST(self):
            if not self.allowed() or self.path!='/dispatch' or self.headers.get('X-Local-Token')!=token:
                self.send(b'Forbidden',403); return
            try:
                length = int(self.headers.get('Content-Length','0'))
                if not 0 < length <= 2*1024**2: raise ValueError('Invalid request length')
                body=json.loads(self.rfile.read(length))
                result={'ok':True,'value':app.dispatch(body['action'], body.get('values'))}
            except Exception as exc: result={'ok':False,'error':str(exc)}
            self.send(json.dumps(result,ensure_ascii=False).encode('utf-8'))
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('LOCAL_URL='+url,flush=True)
    if open_browser: webbrowser.open(url)
    return server


def main(app_class=LocalApp, render_page=page, *, expected_title=STUDIO_TITLE):
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--check',action='store_true',help='Check local startup and exit without loading GPU models')
    args=parser.parse_args()
    app=app_class(args.data)
    server=serve(app,args.port,not args.no_browser and not args.check,render_page)
    if args.check:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with urlopen(f'http://127.0.0.1:{server.server_port}/',timeout=10) as response:
                assert expected_title.encode('utf-8') in response.read()
            print('Startup OK: '+sys.executable,flush=True)
        finally:
            server.shutdown();server.server_close();thread.join();app.pool.shutdown(wait=True)
    else:
        try: server.serve_forever()
        except KeyboardInterrupt: pass
        finally: server.server_close()


if __name__=='__main__':
    main()
