"""Build two trial-only notebooks from #05 and the tested local reference paths."""
import ast
import importlib.util
import json
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[2]/'output/ltx-mv-dual/Colab_Person_Reference_Trial_v0.1.0'
CPU = '06_Prepare_Reference_Models_CPU_Trial.ipynb'
GPU = '07_Generate_Clips_GPU_Dual_Reference_Trial.ipynb'


def load(file):
    spec = importlib.util.spec_from_file_location('reference_build_'+file, HERE/(file+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dual = load('build_colab')
local = load('build')
mv = importlib.util.spec_from_file_location('mv_builder_ref', HERE.parent/'ltx25_mv_colab/build.py')
builder = importlib.util.module_from_spec(mv)
mv.loader.exec_module(builder)
replace = builder.replace_once


def read(name):
    return (HERE/name).read_text(encoding='utf-8')


def cpu_notebook():
    setup = '''#@title ① Driveに接続 / Connect Drive
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}
from google.colab import drive
drive.mount('/content/drive')
''' + read('reference_files.py') + '\n' + read('reference_download.py') + '''
_ref_models = Path(DRIVE_ROOT)/'models'
_ref_models.mkdir(parents=True, exist_ok=True)
_ref_complete = False
print('追加先 / Destination:', _ref_models)
'''
    guard = '''if "_ref_models" not in globals() or not _ref_models.is_dir():
    raise RuntimeError("①から実行してください / Run ① first")
'''
    return builder.base.notebook([
        ('markdown', '''# MV Clip Workflow 06　人物参照の追加準備 / Reference setup · CPU Trial

初回だけ①〜③を順に実行します。Driveに約4.7 GBの空きが必要です。**01・03のモデルはそのまま使用**し、LoRA 2本と人物参照ノード、顔検出器だけを追加します。保存先は05と共通です。

Run ①–③ once. Allow 4.7 GB on Drive. This adds two LoRAs, reference nodes and the detector to the same folder as 05. Existing base models from 01 and 03 are reused.
'''),
        ('code', setup),
        ('markdown', '''## ② 追加ファイルを取得 / Download reference files

配布元と利用条件を確認して実行してください。中断時は①から再実行できます。サイズとSHA-256が一致するファイルは再利用します。不一致のファイルは上書きせず停止します。

Review the sources and terms before running. Restart at ① after interruption. Files with matching SHA-256 are reused. Move mismatched files aside before retrying.

- [MSR V2](https://huggingface.co/LiconStudio/LTX-2.5-Multiple-Subject-Reference) · [ComfyUI-LTX2.5-MSR](https://github.com/liconstudio/ComfyUI-LTX2.5-MSR)
- [Best Face ID](https://huggingface.co/Alissonerdx/LTX-Best-Face-ID) · [Studio node](https://github.com/cityedge/mv-still-studio/tree/2ee32fe88aa4a6bcaa4051079bebefac35999b5e/src/MV_Still_Studio/comfy_nodes/mv_studio_best_face_id) · [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
'''),
        ('code', '#@title ② 追加ファイルを取得 / Download and verify\n'+guard+
         '_ref_complete = False\nprepare_reference_files(_ref_models)\n_ref_complete = True\n'),
        ('markdown', '## ③ Driveへの保存を確定 / Finish saving\n'),
        ('code', '#@title ③ 保存を確定して接続解除 / Flush and unmount\n'+guard+'''if not globals().get('_ref_complete'):
    raise RuntimeError("②を完了してください / Complete ② first")
print("保存中です。完了をお待ちください / Saving. Wait for completion.", flush=True)
drive.flush_and_unmount()
_ref_complete = False
print("保存完了。ランタイムを削除して07へ / Saved. Delete this runtime and open 07.")
'''),
        ('markdown', f'''③の完了後、「ランタイム → ランタイムを接続解除して削除」を実行します。作品の `project.json` と同じ階層に `references` フォルダーを作り、顔写真を置いて **{GPU}** を開きます。

After ③, disconnect and delete the CPU runtime. Place portraits in `references/` beside the project's `project.json` and open 07.
''')], CPU)


def gpu_notebook():
    nb = dual.build_notebook()
    main = dual.extract_bundle(nb)
    cells = {c['id']:c for c in nb['cells']}

    def get(key):
        return ''.join(cells[key]['source'])

    def put(key, text):
        cells[key]['source'] = text.splitlines(keepends=True)

    setup = get('ltx25-01')
    old = ast.get_source_segment(setup, next(n.value for n in ast.walk(ast.parse(setup))
        if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '')=='_sources'))
    local.bind_reference(builder, main)
    for name in ('reference.py','reference_files.py','reference_gpu.py'):
        main[name] = read(name)
    form = replace(main['form.html'], 'let projectEngine =', read('reference.js')+'\nlet projectEngine =')
    main['form.html'] = form.replace('MV Clip Workflow #05', 'MV Clip Workflow 07 · Reference Trial / 05')
    app = replace(main['colab_app.py'], 'from mv_runtime import MVColabApp',
                  'from mv_runtime import MVColabApp\nfrom reference import ReferenceMixin\nfrom reference_files import LORAS')
    app = replace(app, "return {'files': files}", "return {'files': files + [dict(item) for item in LORAS]}")
    app = replace(app, 'class DualColabApp(DualEngine,', 'class DualColabApp(ReferenceMixin, DualEngine,')
    main['colab_app.py'] = replace(app, "model_tag = 'DUAL'", "model_tag = 'DUAL_REFERENCE'")
    runtime = replace(main['ltx25_runtime.py'], 'from ltx25_metrics import PerformanceRecorder',
        'from ltx25_metrics import PerformanceRecorder\n'
        'from reference_gpu import install_reference_nodes, check_reference_nodes, MSR_DIR, FACE_DIR')
    runtime = replace(runtime, '        install_decode_extension(self.comfy)',
                      '        install_decode_extension(self.comfy)\n        install_reference_nodes(self)')
    runtime = replace(runtime, '"--whitelist-custom-nodes", DECODE_EXTENSION,',
                      '"--whitelist-custom-nodes", DECODE_EXTENSION, MSR_DIR, FACE_DIR,')
    main['ltx25_runtime.py'] = replace(runtime, '            missing = classes - object_info.keys()',
        '            self.nodes = check_reference_nodes(object_info)\n            missing = classes - object_info.keys()')
    setup = replace(setup, old, repr(main))
    setup = replace(setup, '/app_mv_dual_v', '/app_mv_reference_trial1_v')
    setup = replace(setup, '#05 · #01 と #03 のモデルが必要です / Requires models from both #01 and #03',
                    '07 · 01、03、06の準備が必要です / Requires 01, 03 and 06')
    setup = replace(setup, '11 files · 80.4 GB', '13 files · 85.1 GB')
    for key, text in (('ltx25-01', setup), ('ltx25-03', get('ltx25-03'))):
        put(key, replace(text, '!= "DUAL"', '!= "DUAL_REFERENCE"'))
    put('mv-intro', '# MV Clip Workflow 07　人物参照 / Dual GPU Reference Trial · 05 ベース\n')
    guide = get('mv-startup-text').replace('両版の11ファイル','LoRAを含む13ファイル').replace(
        'stage 11 files', 'stage 13 files including LoRAs').replace('80.4 GB','85.1 GB')
    put('mv-startup-text', read('reference_guide.md')+'\n'+guide)
    put('ltx25-02', '''## ② 動画を作る / Create a clip

作品 → カットを適用 → 個別設定の **人物参照** を開き、顔写真を選択。画像は作品の `references/` に置き、追加後は「一覧を更新」を押します。初期値はオフです。

Apply a cut, then select a portrait under **Person reference**. Refresh after adding images to the project's `references/` folder. Off by default.
''')
    nb['metadata']['colab']['name'] = GPU
    return nb


def build(output=OUTPUT):
    output.mkdir(parents=True, exist_ok=True)
    files = []
    for name, nb in [(CPU, cpu_notebook()), (GPU, gpu_notebook())]:
        for cell in nb['cells']:
            if cell['cell_type']=='code':
                compile(''.join(cell['source']), cell['id'], 'exec')
        target = output/name
        target.write_text(json.dumps(nb, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        files.append(target)
    archive = output.parent/(output.name+'.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, path.name)
    return archive


if __name__=='__main__':
    print(build())
