"""Build #10, the self-contained CPU companion to the selective #11 workspace."""
import ast
import json
import re

import build_select as gpu
import reference_files as reference
import repair_files as repair
import vocal_worker as vocal
import upscale_profiles as sr

base = gpu.base.ref.builder
read = gpu.read
CPU = '10_Prepare_Models_CPU.ipynb'
OUTPUT = gpu.OUTPUT.with_name(CPU)


def catalog():
    specs = []

    def add(group, entries, gated=False):
        for item in entries:
            item = dict(item, group=group, gated=gated, required=group in ('vocals','upscale','liveaction'))
            if 'url' not in item:
                repo = base.base.MANIFEST if gated else item
                path = (item['folder']+'/'+item['name']) if gated else item.get('path', item['name'])
                item['url'] = f"https://huggingface.co/{repo['repo_id']}/resolve/{repo['revision']}/{path}?download=true"
            if not gated and not re.fullmatch('[a-f0-9]{64}', item['sha256']):
                raise ValueError(item['name'])
            specs.append(item)

    for i, (key, files, node) in enumerate((
        ('ltx25', base.base.MANIFEST['files'], reference.MSR_DIR),
        ('ltx23', base.MANIFEST23['files'], reference.FACE_DIR),
    )):
        add(key, files, gated=i == 0)
        add(key, [reference.LORAS[i]])
        add(key, [f for f in reference.NODES if f['folder'].split('/')[2] == node])
    add('repair', repair.QWEN + repair.REPAIR_EXTRA)
    add('vocals', [dict(folder='demucs', name=vocal.MODEL, url=vocal.MODEL_URL,
                        bytes=vocal.SIZE, sha256=vocal.SHA256)])
    # Read the pinned checkpoint without importing the CUDA inference adapter.
    weights = next(n.value for n in ast.parse(read('upscale_models.py')).body if isinstance(n, ast.Assign)
                   and getattr(n.targets[0], 'id', None) == 'WEIGHTS')
    name, digest, link = ast.literal_eval(weights)['efrlfn4']
    file_id = link.split('/d/')[1].split('/')[0]
    add('upscale', [dict(folder='upscale_models', name=name, bytes=2035631, sha256=digest,
                         manual=link, url=f'https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t')])
    add('liveaction', [dict(folder='upscale_models', name=sr.LIVE_NAME, bytes=sr.LIVE_SIZE,
                            sha256=sr.LIVE_HASH, url=sr.LIVE_URL)])
    if len({(s['folder'],s['name']) for s in specs}) != len(specs):
        raise ValueError('Duplicate model path')
    return specs


def notebook():
    # Keep the same isolated SDK, worker protocol and credential lifetime as #01.
    def original(name):
        return (base.base.HERE/name).read_text(encoding='utf-8')
    controller = original('browser_controller.py')
    controller = (controller[:controller.index('def license_panel')] +
                  controller[controller.index('def ensure_sdk'):controller.index('def browser_download')])
    worker = original('browser_worker.py')
    compile(worker, 'browser_worker.py', 'exec')
    repo = {k:base.base.MANIFEST[k] for k in ('repo_id','revision')}
    panel = read('prepare_panel.html').replace('__SCRIPT__', read('prepare_panel.js'))
    code = '''#@title Driveに接続してモデルを選択 / Connect Drive and select models
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}
''' + controller + '\n' + read('prepare_models.py') + '\n' + (
        f'_CPU10_FILES = {catalog()!r}\n_CPU10_REPO = {repo!r}\n'
        f'_CPU10_WORKER = {worker!r}\n_CPU10_PANEL = {panel!r}\n'
        '_MV_CPU10 = open_preparation(DRIVE_ROOT, globals().get("_MV_CPU10"))\n')
    compile(code, CPU, 'exec')
    return base.base.notebook([
        ('markdown', f'''# MV Clip Workflow 10　モデルの準備 / Model setup · CPU · {gpu.VERSION}

**CPU（アクセラレータなし）** で下のセルを実行し、Driveへのアクセスを許可します。使う機能を選び、不足分を取得してください。完了後は「保存を確定して終了」を押し、保存完了を待ってランタイムを削除します。

Run the cell on **CPU (no accelerator)** and allow Drive access. Select features and download missing files. Click **Finish and save**, wait for confirmation, then disconnect and delete the runtime.
'''),
        ('code', code),
        ('markdown', read('prepare_guide.md')),
    ], CPU)


def build(path=OUTPUT):
    nb = notebook()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nb, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return path


if __name__ == '__main__':
    print(build())
