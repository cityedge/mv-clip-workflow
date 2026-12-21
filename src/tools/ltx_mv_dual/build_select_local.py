"""Build the portable Windows package from the same #11 workspace and core."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from urllib.parse import urlsplit

import build_select as source
import build_prepare

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parent/'ltx25_local'
MV = HERE.parent/'ltx25_mv_local'
VERSION = source.VERSION
OUTPUT = source.OUTPUT.parents[1]/('MV_Clip_11_Local_'+VERSION)
LAUNCHER = 'Start_MV_Clip_11_Local.cmd'
MODEL_DIRS = ('models/demucs','models/upscale_models')


def local_bundle():
    bundle = source.base.ref.dual.extract_bundle(source.notebook())
    change = source.replace
    # Resolve weights in the app. The local worker never downloads or installs anything.
    worker = bundle['upscale_worker.py']
    worker = source.section(worker,"    if sys.platform == 'win32':","    with contextlib.redirect_stdout",'')
    bundle['upscale_worker.py'] = change(worker,'            efrlfn.prepare_weights(drive, cache, 4)\n','')
    upscale = bundle['select_upscale.py']
    bundle['select_upscale.py'] = change(upscale,'args, stdin=subprocess.PIPE',
                                         'args, env=self.upscale_env(), stdin=subprocess.PIPE')
    # The shared server receives ordinary ComfyUI uploads, not Colab job paths.
    repair = bundle['repair.py']
    if repair.count('ColabApp.submit_and_wait(self, ') != 2:
        raise ValueError('Check repair transport')
    bundle['repair.py'] = repair.replace('ColabApp.submit_and_wait(self, ', 'self.submit_repair(')
    rt = change(bundle['ltx25_runtime.py'],
        "guide_memory = self.preferences['guide_reserve'] != 'off'",
        "guide_memory = 'LTX25ColabAddGuide' in self.nodes and self.preferences['guide_reserve'] != 'off'")
    bundle['ltx25_runtime.py'] = change(rt,"plan['guide_reserve'] = self.preferences['guide_reserve']",
                                      "plan['guide_reserve'] = self.preferences['guide_reserve'] if guide_memory else 'off'")
    # The local worker uses the shared restart guards and queue, but only sends /free.
    for name in ('ltx25_runtime.py','select_policy.py'):
        for a,b in (('エンジンの再起動','モデル解放'),('エンジンを再起動','モデルを解放'),
                    ('再起動','モデル解放'),('Engine restarted','Models released'),
                    ('Restarting the engine','Releasing models'),('Restarting','Releasing models'),
                    ('Restart cancelled','Model release cancelled'),('Engine restart','Model release'),
                    ('the engine restart','model release'),('start the restart','start model release')):
            bundle[name] = bundle[name].replace(a,b)
    form = change(bundle['form.html'], "  $('retry').hidden=",
                  """  if(session11.offline&&tab!=='monitor'&&tab!=='upscale'){
    run.disabled=true;run.title=t('生成にはComfyUI接続が必要です|Connect to ComfyUI to generate');
  }
  $('retry').hidden=""")
    form = change(form, 'localize();\nvoid exclusive', '''window.flushDraft=saveDraft;
window.prepareLocalExit=async()=>{
  if(occupied()||batch||submitting)throw Error(t('処理・保存を完了してから終了してください|Finish processing and saving first'));
  await saveDraft();
};
localize();
void exclusive''')
    form = change(form,'  policy.sync();voiceControls();',"""  policy.sync();voiceControls();
  if(!session11.guideNode)$('guideReserve').disabled=true;""")
    form = change(form,'<div class="line"><b data-t="全作品共通の設定',
        '''<small id="localCapabilities" class="policyNote" hidden data-t="FLF2Vのメモリ確保ノードが見つからないため、標準ガイドを使います。|Guide memory node unavailable. FLF2V uses the standard guide."></small>
 <div class="line"><b data-t="全作品共通の設定''')
    form = change(form, "  $('policySave').disabled=", """  $('localCapabilities').hidden=session11.guideNode;
    if(!session11.guideNode)$('guideReserve').disabled=true;
    $('policySave').disabled=""")
    for a,b in (('①で追加|Enable in ①','接続設定を確認|Check connection'),
                ('①で顔補修を追加|Enable face repair in ①','接続設定で顔補修を確認|Check face repair in Connection'),
                ('ComfyUIを再起動|Restart ComfyUI','モデルを解放|Release models'),
                ('現在のモデル構成で再起動します。モデルを追加したら①→②を再実行してください。|Restart with the current models. To enable newly added models, rerun ① then ②.',
                 '待機中のComfyUIからモデルを解放します。モデル追加後は上部の接続設定から再接続してください。|Releases models on the idle server. After adding models, reconnect under Connection.'),
                ('再起動|Restart','モデル解放|Release models'),
                ('再起動します','モデルを解放します'),('エンジンを再起動し','モデルを解放し'),('再起動','モデル解放'),
                ('Restart (recommended)','Release (recommended)'),('Start fresh even','Release models even'),
                ('Long clip restart','Long clip release'),('Restart above','Release models above'),
                ('the engine restarts and retries','the app releases models and retries'),
                ('Drive保存を再試行|Retry Drive save','保存を再試行|Retry save'),
                ('Driveの原曲','原曲'),('original on Drive','original file')):
        form = form.replace(a,b)
    bundle['form.html'] = change(form, '</style>', '#mv09 #manage{display:none!important}</style>')
    return bundle


def model_repository(url):
    """Return the publisher and repository for this specific model variant."""
    parts = urlsplit(url)
    if parts.hostname == 'huggingface.co':
        owner, repo, action, _ = parts.path.lstrip('/').split('/', 3)
        if owner and repo and action == 'blob':
            return owner, f'https://huggingface.co/{owner}/{repo}'
    if parts.hostname == 'dl.fbaipublicfiles.com' and parts.path.startswith('/demucs/'):
        return 'facebookresearch', 'https://github.com/facebookresearch/demucs'
    if parts.hostname == 'drive.google.com' and parts.path == '/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view':
        return 'EvgeneyBogatyrev', 'https://github.com/EvgeneyBogatyrev/EfRLFN#model-weights'
    raise ValueError('Missing model repository for '+url)


def model_sources():
    """Use the pinned download catalog for both local documentation and setup links."""
    models = {}
    for item in build_prepare.catalog():
        if '/' in item['folder']:  # Colab-only node files and detector assets
            continue
        root = 'App' if item['group'] in ('vocals','upscale','liveaction') else 'ComfyUI'
        name = item['name']
        if name in models:
            raise ValueError('Ambiguous setup link: '+name)
        url = item.get('manual',item['url']).replace('/resolve/','/blob/').removesuffix('?download=true')
        publisher, repository = model_repository(url)
        models[name] = dict(group=item['group'],path=f"{root}/models/{item['folder']}/{name}",
                            url=url,gb=item['bytes']/1e9,publisher=publisher,repository=repository)
    return models


def setup_page(models):
    nodes = {}
    for src in (build_prepare.reference.MSR_SOURCE,build_prepare.repair.LTX_SOURCE):
        repo,rev = src.removeprefix('https://raw.githubusercontent.com/').rstrip('/').rsplit('/',1)
        nodes[repo.split('/')[-1]] = f'https://github.com/{repo}/tree/{rev}/'
    # Only links from the build are offered. Never turn server error text into a URL.
    sources = json.dumps(dict(models=models,nodes=nodes)).replace('<',r'\u003c')
    return source.replace((HERE/'local_connect.html').read_text('utf-8'),'__SETUP_SOURCES__',sources)


def model_list(models=None):
    if models is None:
        models = model_sources()
    rows = ['# モデル配置表 / Model locations','',
            '「ファイル」から指定の版を取得します。「配布元」では、その版を配布しているリポジトリの説明や利用条件を確認できます。',
            'Use **File** for the exact weights and **Repository** for the publisher’s documentation and terms.','',
            'ComfyUI のモデルは、同じファイル名なら各分類のサブフォルダーにも置けます。同名候補が複数ある場合は整理してください。',
            'Keep the exact filename. A unique subfolder match within the same ComfyUI loader is accepted.',
            '`App/` は起動用 .cmd のあるフォルダーです。アップスケールは使うモデルだけ配置できます。',
            '`App/` is the folder containing the launcher. Install either or both upscalers.','']
    for key,label in [('ltx25','LTX 2.5 + MSR V2'),('ltx23','LTX 2.3 + Best Face ID'),
                      ('repair','顔補修 / Face repair'),('vocals','Demucs'),('upscale','EfRLFN'),
                      ('liveaction','LiveActionSR Quality · FHD / 720p')]:
        rows.extend(['## '+label,''])
        if key == 'upscale':
            rows.extend(['Google Drive は、EfRLFNの開発者が「Model Weights」の4×で案内している配布先です。',
                         'The EfRLFN developers link to this Google Drive file under **Model Weights → 4×**.',''])
        file_label = {'vocals':'ダウンロード / Download','upscale':'Google Drive'}.get(key,'開く / Open')
        rows.extend(['| 保存先 / Destination | サイズ / Size | ファイル / File | 配布元 / Repository |',
                     '| --- | ---: | --- | --- |'])
        for item in models.values():
            if item['group']==key:
                size = f"{item['gb']*1e6:.0f} KB" if item['gb'] < .001 else f"{item['gb']:.3f} GB"
                rows.append(f"| `{item['path']}` | {size} | [{file_label}]({item['url']}) "
                            f"| [{item['publisher']}]({item['repository']}) |")
        rows.append('')
    return '\n'.join(rows)


def build(output=OUTPUT):
    spec = spec_from_file_location('local_package', LOCAL/'build.py')
    pack = module_from_spec(spec)
    spec.loader.exec_module(pack)
    # Adapt the older shared local transports without changing their standalone releases.
    local_app = source.replace((LOCAL/'app.py').read_text('utf-8'),
        ",\n                    'tiled': 'LTX25ColabTiledDecode' in self.nodes", '')
    local_app = source.replace(local_app, ",['tiled','tiled']", '')
    local_app = source.monitor_transport(local_app)
    # Only the Windows Generator exposes shutdown. Reply before stopping the
    # HTTP loop, from the authenticated request thread, never from serve_forever.
    send = "            self.send(json.dumps(result,ensure_ascii=False).encode('utf-8'))"
    local_app = source.replace(local_app, send, """            try:
                self.send(json.dumps(result,ensure_ascii=False).encode('utf-8'))
            finally:
                if result['ok'] and body['action']=='local_shutdown' and result['value'].get('shutdown'):
                    self.server.shutdown()""")
    local_app = source.replace(local_app, '        finally: server.server_close()',
                               '        finally: server.server_close();app.pool.shutdown(wait=True)')
    local_app = source.section(local_app,'                    if not raw:', '                    if isinstance(raw, str):','')
    local_app = source.replace(local_app,"                history = self.api('/history/'+prompt_id).get(prompt_id)",
        """                if cancelled:
                    history = self.api('/history/'+prompt_id, timeout=5).get(prompt_id)
                else:
                    try:
                        history = connection.history(prompt_id)
                    except TimeoutError as exc:
                        raise TimeoutError('応答がありません。ComfyUIのキューを確認し、処理終了後に再接続してください / '
                                           'ComfyUI status check timed out. Check the queue and reconnect once idle.') from exc
                    except InterruptedError:
                        if not self.cancel.is_set():
                            raise
                        continue  # Send the targeted cancellation on the next iteration.""")
    local_app = source.section(local_app, "                    self.api('/queue', {'delete': [prompt_id]})",
                               '                try:\n                    raw = connection.recv()', '''                    try:
                        self.cancel_prompt(prompt_id)
                    except (OSError, RuntimeError, ValueError):
                        # Never stop the shared server or interrupt another job.
                        self.update(message='中止要求に失敗・終了待ち / Cancellation failed, waiting for job exit')
''')
    local_app = source.replace(local_app, '                if time.monotonic()-last_history < 2:',
        '''                if self.cancel.is_set() and not cancelled:
                    continue  # Handle a click during recv before polling for results.
                if time.monotonic()-last_history < 2:''')
    mv_app = source.replace((MV/'app.py').read_text('utf-8'),
        "                if 'LTX25ColabTiledDecode' not in self.nodes:\n                    values['tiled'] = False\n", '')
    files = {'app.py':HERE/'select_local.py',
             'dual_local.py':HERE/'app.py','folder_picker.py':MV/'folder_picker.py',
             'nvml_probe.py':MV/'nvml_probe.py',
             'local_environment.py':HERE/'local_environment.py',
             'setup_packages.py':HERE/'setup_packages.py',
             'local-paths.example.json':HERE/'local-paths.example.json',
             'README_JA_EN.md':HERE/'select_local.md'}
    # Standalone custom nodes, with their licenses. Never collect the user's installed nodes.
    addons = HERE.parents[1]/'MV_Still_Studio/comfy_nodes'
    for name,extras in (('mv_studio_best_face_id',['NOTICE','face_crop.py','ltx_identity_overlap.py',
                                                  'reference_temporal_offset.py']),
                        ('mv_studio_face_fix',['nodes.py'])):
        for part in ['__init__.py','LICENSE',*extras]:
            files[f'custom_nodes/{name}/{part}'] = addons/name/part
        files[f'custom_nodes/{name}/setup_detector.py'] = addons/'mv_studio_face_fix/setup_detector.py'
    models = model_sources()
    documents = {'MODEL_LIST.md':model_list(models),'local_connect.html':setup_page(models),
                 'local_app.py':local_app,'mv_app.py':mv_app}
    pack.package_bundle(local_bundle(),output,files,LAUNCHER,portable_launcher=HERE/LAUNCHER,
                        empty_dirs=MODEL_DIRS,documents=documents)


if __name__ == '__main__':
    build()
