"""Package the shared Colab core without changing the notebook release."""
import ast
import importlib.util
import json
from pathlib import Path
import shutil
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUTPUT=ROOT/'output/ltx25-local/LTX25_Local_v0.1.2'


def build():
    spec=importlib.util.spec_from_file_location('colab_builder',HERE.parent/'ltx25_colab/build.py')
    builder=importlib.util.module_from_spec(spec); spec.loader.exec_module(builder)
    package(builder.gpu_notebook(), OUTPUT, {name: HERE/name for name in ('app.py','README_JA_EN.md')},
            'Start_LTX25_Local.cmd')
    return OUTPUT


def extract_bundle(notebook):
    code=next(''.join(cell['source']) for cell in notebook['cells'] if cell['cell_type']=='code')
    assignment=next(n for n in ast.walk(ast.parse(code)) if isinstance(n,ast.Assign)
                    and any(isinstance(t,ast.Name) and t.id=='_sources' for t in n.targets))
    return ast.literal_eval(assignment.value)


def package(notebook, output, app_files, launcher_name, *, expected_model=None):
    package_bundle(extract_bundle(notebook), output, app_files, launcher_name, expected_model=expected_model)


def package_bundle(bundle, output, app_files, launcher_name, *, expected_model=None, heading=None,
                   portable_launcher=None, documents=None, empty_dirs=()):
    manifest=json.loads(bundle['manifest.json'])
    model=manifest.get('model','LTX25')
    if expected_model is not None:
        if model != expected_model or 'mv_runtime.py' not in bundle:
            raise ValueError(f'Expected the {expected_model} MV GPU notebook')
        if 'supports_full8 = True' not in bundle['mv_runtime.py'] or 'id="full8"' not in bundle['form.html']:
            raise ValueError('Use the MV Clip Workflow v0.5.0 or newer GPU notebook')
    engine=output/'engine';engine.mkdir(parents=True,exist_ok=True)
    for name,source in bundle.items(): (engine/name).write_text(source,encoding='utf-8')
    for name,source in app_files.items():
        (output/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,output/name)
    for name,body in (documents or {}).items():
        (output/name).write_text(body,encoding='utf-8')
    shutil.copyfile(HERE/'requirements.txt',output/'requirements.txt')
    # A movable package for this PC: use its existing project environment.
    # No dependency installation, global Python fallback or environment rebuild.
    if not portable_launcher:
        python=ROOT/'.venv/Scripts/python.exe'
        if not python.is_file():
            raise FileNotFoundError('Project Python environment is unavailable: '+str(python))
        (output/'python_path.txt').write_text(str(python)+'\n',encoding='utf-8')
    launcher=(portable_launcher or HERE/'Start_LTX25_Local.cmd').read_text('utf-8')
    (output/launcher_name).write_bytes(launcher.replace('\n','\r\n').encode('utf-8'))
    prompts=HERE.parent/'ltx25_colab/DEFAULT_PROMPTS_JA_EN.txt'
    if expected_model:
        heading=heading or {'LTX23':'LTX 2.3','LTX25':'LTX 2.5'}[model]+' MV Local Studio'
        body=prompts.read_text('utf-8').split('\n',2)[2]
        (output/prompts.name).write_text(heading+' — デフォルトプロンプト / Default prompts\n'+body,encoding='utf-8')
    else:
        shutil.copyfile(prompts,output/prompts.name)
    extension=output/'custom_nodes/ltx25_colab_decode';extension.mkdir(parents=True,exist_ok=True)
    node_files = {'__init__.py': bundle['ltx25_guide.py']}
    if 'ltx25_tiled_decode.py' in bundle:  # Older notebook packages register both nodes.
        node_files = {
            'guide.py': bundle['ltx25_guide.py'],
            'tiled_decode.py': bundle['ltx25_tiled_decode.py'],
            '__init__.py': ('from .tiled_decode import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS\n'
                            'from .guide import GUIDE_NODE_CLASS_MAPPINGS, GUIDE_NODE_DISPLAY_NAME_MAPPINGS\n'
                            'NODE_CLASS_MAPPINGS.update(GUIDE_NODE_CLASS_MAPPINGS)\n'
                            'NODE_DISPLAY_NAME_MAPPINGS.update(GUIDE_NODE_DISPLAY_NAME_MAPPINGS)\n')}
    for name, body in node_files.items():
        (extension/name).write_text(body,encoding='utf-8')
    archive=output.parent/(output.name+'.zip')
    names=[*app_files,*(documents or {}),launcher_name,'requirements.txt','DEFAULT_PROMPTS_JA_EN.txt']
    if not portable_launcher:
        names.append('python_path.txt')
    files=[output/n for n in names]+[engine/n for n in bundle]+[extension/n for n in node_files]
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for name in empty_dirs:
            (output/name).mkdir(parents=True,exist_ok=True)
            z.writestr(name+'/',b'')  # Directory entry only, even on a rebuild with weights installed.
        for path in files:
            z.write(path,path.relative_to(output))
    print(archive)

if __name__=='__main__': build()
