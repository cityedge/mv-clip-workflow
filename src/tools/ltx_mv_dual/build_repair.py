"""Package standalone 08/09 trials without updating the 07 or public notebooks."""
import ast
import json
from pathlib import Path
import textwrap
import zipfile

import build_reference as ref

HERE = Path(__file__).resolve().parent
STUDIO = HERE.parents[1]/'MV_Still_Studio/comfy_nodes/mv_studio_face_fix'
OUTPUT = ref.OUTPUT.parent/'Colab_Face_Repair_Trial_v1.0.0-alpha.6'
CPU = '08_Prepare_Repair_Models_CPU_Trial.ipynb'
GPU = '09_Generate_Clips_GPU_Dual_Face_Repair_Trial.ipynb'
read, replace = ref.read, ref.replace


def cpu_notebook():
    downloader = read('reference_download.py').split('def prepare_reference_files')[0]
    setup = '''#@title ① Driveに接続 / Connect Drive
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}
from google.colab import drive
drive.mount('/content/drive')
''' + read('repair_files.py').split('def install_repair')[0] + '\n' + downloader + '''
_fix_models = Path(DRIVE_ROOT)/'models'
_fix_models.mkdir(parents=True,exist_ok=True)
_fix_saved = False
print("追加先 / Destination:",_fix_models)
'''
    return ref.builder.base.notebook([
        ('markdown', '''# MV Clip Workflow 08　顔補修の追加準備 / Face repair · CPU trial
01・03・06の準備済み環境に約14.25 GBを追加します。CPUで①〜③を順に実行します。通常版のQwenは不要です。

Run ①–③ once on CPU after 01, 03 and 06. Allow 14.25 GB of extra Drive space. The regular Qwen weights are optional.
'''),
        ('code', setup),
        ('markdown', '''## ② 追加モデル・ノードの取得 / Add models and nodes
[Qwen Image 2.1 Turbo](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) · [LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo/tree/ced6bad92b82f90028e1e1fd5a37527302550fc5) · [Face Fix detector](https://github.com/vrgamegirl19/VRGDG_CustomNodePack/tree/b00d2f64268a9aba6ec39d1fc4efce302df3b3c8/optional_nodes/face_fix)

配布条件を確認してください。ダウンロード後のDriveへのコピーと検証には数分かかる場合があります。大きなファイルでは各工程の経過秒数を約15秒ごとに表示します。全13件の確認完了後に③を実行してください。

中断後は①から再実行できます。検証済みファイルは再利用し、内容が違う既存ファイルは上書きしません。

Review the terms before running. Copying to Drive and verification can take several minutes. For large files, each stage reports elapsed time every 15 seconds. Wait for all 13 files to be verified before running ③.

Rerun from ① after interruption. Matching files are reused. Move any mismatches aside before retrying.
'''),
        ('code', '''#@title ② 取得して照合 / Download and verify
_fix_saved = False
if '_fix_models' not in globals() or not _fix_models.is_dir():
    raise RuntimeError('①を実行 / Run ① first')
_fix_files = REPAIR_EXTRA + QWEN
for i, item in enumerate(_fix_files, 1):
    print(f"[{i}/{len(_fix_files)}] {item['name']}", flush=True)
    ensure_asset(_fix_models,item)
_fix_saved = True
print("全ファイルを確認しました。③を実行 / Verified. Continue with ③.")
'''),
        ('code', '''#@title ③ 保存を確定して接続解除 / Finish saving and disconnect
if not globals().get('_fix_saved'):
    raise RuntimeError('②を完了 / Complete ② first')
drive.flush_and_unmount()
_fix_saved = False
print("保存完了。ランタイムを削除して09へ / Saved. Delete the runtime and open 09.")
''')], CPU)


def form_html(prompt):
    download = (HERE.parent/'ltx25_colab/download.js').read_text('utf-8')
    js = replace(read('workspace.js'), '__DEFAULT_PROMPT__', json.dumps(prompt))
    js = replace(js, '// INSERT VIEWER', read('workspace_viewer.js'))
    js = replace(js, '// INSERT DIAGNOSTICS', read('workspace_diagnostics.js'))
    return (read('workspace.html') + '\n<style>\n' + read('workspace.css')
            + '\n</style>\n<script>\n' + download + '\n' + js + '\n</script>')


def gpu_notebook():
    nb = ref.gpu_notebook()
    main = ref.dual.extract_bundle(nb)
    cells = {c['id']:c for c in nb['cells']}
    get = lambda key: ''.join(cells[key]['source'])
    def put(key,s):
        cells[key]['source'] = s.splitlines(keepends=True)
    setup = get('ltx25-01')
    old = ast.get_source_segment(setup, next(n.value for n in ast.walk(ast.parse(setup))
        if isinstance(n,ast.Assign) and getattr(n.targets[0],'id','')=='_sources'))
    for name in ('repair.py','repair_files.py','repair_io.py','workspace_media.py'):
        main[name] = read(name)
    # The standalone and legacy notebooks retain their original media contract.
    core = replace(main['ltx25_core.py'], 'long_mode=False, end_image_path=""):',
                   'long_mode=False, end_image_path="", padding=None):')
    core = replace(core, '    directory.mkdir(parents=True, exist_ok=False)',
                   '''    from workspace_media import frame_window, ZERO
    frame_window(plan, padding or ZERO)
    directory.mkdir(parents=True, exist_ok=False)''')
    core = replace(core, '    conditioning_count = round(', '''    if plan.get('pre_frames') or plan.get('post_frames'):
        from workspace_media import conditioning
        return conditioning(audio_path, directory, plan)
    conditioning_count = round(''')
    main['ltx25_core.py'] = replace(core, 'batch_index=0, length=plan["frames"]',
                                    'batch_index=plan.get("pre_frames", 0), length=plan["frames"]')
    mv = replace(main['mv_runtime.py'], 'self.render_reader=RenderReader()',
                 'from workspace_media import WorkspaceReader\n        self.render_reader=WorkspaceReader()')
    mv = replace(mv, "('reference','engine','prompt','seed',", "('padding','reference','engine','prompt','seed',")
    main['mv_runtime.py'] = replace(mv, '        atomic_json(path,record)',
        "            if 'frame_plan' in ctx: record['last_success']['frame_plan'] = ctx['frame_plan']\n"
        '        atomic_json(path,record)')
    for name, src in [('studio_fix.py','nodes.py'),('STUDIO_FACE_LICENSE','LICENSE'),('repair_template.json','workflow_api.json')]:
        main[name] = (STUDIO/src).read_text(encoding='utf-8')
    prompt = json.loads(main['repair_template.json'])['11']['inputs']['prompt']
    main['form.html'] = form_html(prompt)
    app = replace(main['colab_app.py'], 'from reference_files import LORAS',
                  'from reference_files import LORAS\nfrom repair_files import QWEN\nfrom repair import RepairMixin')
    app = replace(app, 'in LORAS]', 'in LORAS + QWEN]')
    app = replace(app, 'class DualColabApp(ReferenceMixin,', 'class DualColabApp(RepairMixin, ReferenceMixin,')
    main['colab_app.py'] = replace(app, "'DUAL_REFERENCE'", "'DUAL_REPAIR09_TABS6'")
    rt = replace(main['ltx25_runtime.py'], 'from reference_gpu import',
                 'from repair_files import install_repair, check_repair, REPAIR_DIR\nfrom reference_gpu import')
    rt = replace(rt, 'end_image_path=values.get("end_image", ""))',
                 'end_image_path=values.get("end_image", ""), padding=values.get("padding"))')
    rt = replace(rt, 'restarted = self.prepare_generation_backend(plan, directory)',
                 'restarted = self.prepare_workspace_backend(plan, directory)')
    rt = replace(rt,'        install_reference_nodes(self)','        install_reference_nodes(self)\n        install_repair(self)')
    rt = replace(rt,'DECODE_EXTENSION, MSR_DIR, FACE_DIR,','DECODE_EXTENSION, MSR_DIR, FACE_DIR, REPAIR_DIR,')
    rt = replace(rt,'self.nodes = check_reference_nodes(object_info)',
                 'self.nodes = check_reference_nodes(object_info)\n            check_repair(object_info)')
    rt = replace(rt,'class ColabApp:',read('repair_progress.py')+'\n\nclass ColabApp:')
    rt = replace(rt,'        current_node = None', '''        current_node = None
        repair_progress = (RepairProgress(graph, self.log)
                           if graph.get("5309", {}).get("class_type") == "MV09Read" else None)''')
    rt = replace(rt,'                            if message.get("type") == "executing":',
                 '''                            if repair_progress is not None:
                                detail = repair_progress.event(message.get("type"), data)
                                if detail:
                                    self.update(message=detail)
                            elif message.get("type") == "executing":''')
    # ComfyUI's local scratch output is required, the general Drive output is not.
    rt = replace(rt, 'self.backend_output, self.drive_root / "output")', 'self.backend_output)')
    main['ltx25_runtime.py'] = replace(rt, 'destination = self.drive_root / "output" / name',
                                       'destination = directory  # MV saves are handled by finish_outputs')
    setup = replace(setup,old,repr(main))
    setup = replace(setup, '/app_mv_reference_trial1_v', '/app_mv_repair_trial6_v')
    setup = replace(setup, '07 · 01、03、06の準備が必要です / Requires 01, 03 and 06',
                    '09 · 01、03、06、08の準備が必要です / Requires 01, 03, 06 and 08')
    setup = replace(setup, '13 files · 85.1 GB','16 files · 99.3 GB')
    for key, value in [('ltx25-01',setup), ('ltx25-03',get('ltx25-03'))]:
        put(key,replace(value,'!= "DUAL_REFERENCE"', '!= "DUAL_REPAIR09_TABS6"'))
    put('mv-intro', '# MV Clip Workflow 09　MV生成と顔補修 / Dual GPU + Face Repair · v1.0.0-alpha.6\n')
    put('mv-startup-text', read('repair_guide.md'))
    put('mv-runtime-notes', get('mv-runtime-notes').replace('cityedge · v1.0.20 · ', ''))
    put('ltx25-02', '## ② MV制作 / MV workspace\n\n作品とカットを選んでください。顔補修もこの画面で行えます。\n\nChoose a project and cut. Face repair is in the same workspace.\n')
    put('ltx25-04', '## 保存・終了 / Save and finish\n\n「終了」→「Drive保存を確定して終了」が完了したら、Colabの「ランタイム → ランタイムを接続解除して削除」を実行してください。\n\nChoose **Finish → Finish and save to Drive**, wait for confirmation, then choose **Runtime → Disconnect and delete runtime**.\n')
    nb['cells'] = [c for c in nb['cells'] if c['id'] not in ('mv-manual-guide','mv-manual-text','mv-open-form')]
    nb['metadata']['colab']['collapsed_sections'] = ['mv-startup-guide']

    nb['metadata']['colab']['name'] = GPU
    return nb


def progress_cell(notebook):
    """Apply the same progress listener to a running 09 without a new setup."""
    rt = ref.dual.extract_bundle(notebook)['ltx25_runtime.py']
    method = next(n for n in ast.walk(ast.parse(rt)) if isinstance(n,ast.FunctionDef) and n.name=='submit_and_wait')
    listener = '\n'.join(rt.splitlines()[method.lineno-1:method.end_lineno])
    return '''#@title 09 顔補修の進捗表示を更新 / Update face repair progress
def _update_repair_progress(app):
    import json, time, uuid
    from ltx25_runtime import ColabApp, execution_error_message, log_tail
    if getattr(app,'model_tag',None) not in ('DUAL_REPAIR09','DUAL_REPAIR09_TABS','DUAL_REPAIR09_TABS3','DUAL_REPAIR09_TABS5','DUAL_REPAIR09_TABS6') or not isinstance(app,ColabApp):
        raise RuntimeError('09の①を実行 / Run setup in 09 first')
''' + textwrap.indent(read('repair_progress.py'),'    ')+'\n'+listener+'''

    with app.lock:
        if app.state['busy'] or app.pending_save or app.repair_pending:
            raise RuntimeError('生成と保存の完了後に実行してください / Wait until idle')
        original = getattr(ColabApp.submit_and_wait,'_before_progress',ColabApp.submit_and_wait)
        def dispatch(self, graph):
            if graph.get('5309',{}).get('class_type') == 'MV09Read':
                return submit_and_wait(self, graph)
            return original(self, graph)
        dispatch._before_progress = original
        ColabApp.submit_and_wait = dispatch
    print("次の顔補修から枚数と区間を表示します / Counts enabled for the next repair.")

_update_repair_progress(globals().get('_LTX25'))
'''


def build(output=OUTPUT):
    output.mkdir(parents=True,exist_ok=True)
    archive = output.with_suffix(output.suffix+'.zip')
    pair = [(CPU,cpu_notebook()),(GPU,gpu_notebook())]
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for name,nb in pair:
            for cell in nb['cells']:
                if cell['cell_type']=='code':
                    compile(''.join(cell['source']),cell['id'],'exec')
            target = output/name
            target.write_text(json.dumps(nb,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            z.write(target,name)
    return archive


if __name__=='__main__':
    print(build())
