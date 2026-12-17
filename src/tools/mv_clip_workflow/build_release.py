"""Build the two MV Clip Workflow distribution archives without publishing them."""
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/'ltx_mv_dual'))
import build_prepare as cpu
import build_select as gpu
import build_select_local as local

VERSION = gpu.VERSION
OUTPUT = ROOT.parent/'output/mv-clip-workflow'
CPU = '01_MV_Clip_Downloader_CPU.ipynb'
GPU = '02_MV_Clip_Generator_GPU.ipynb'
LAUNCHER = 'Start_MV_Clip_Generator.cmd'
STANDARD = 'MV_Clip_Workflow_'+VERSION
WINDOWS = 'MV_Clip_Generator_Local_Windows_'+VERSION
SUMS = 'SHA256SUMS-'+VERSION+'.txt'


def read(name):
    return (HERE/name).read_text(encoding='utf-8')


def guide():
    template = read('manual.html')
    headings = []
    for lang, slot in [('ja','JAPANESE'),('en','ENGLISH')]:
        body = read('guide_'+lang+'.html').replace('</h1>', ' · '+VERSION+'</h1>', 1)
        sections = re.findall(r'<section id="([\w-]+)"',body)
        if len(set(sections)) != len(sections) or not sections:
            raise ValueError(lang)
        headings.append(sections)
        number = iter(range(1, len(sections)))
        body = re.sub('<h2>', lambda _: f'<h2><span>{next(number):02d}</span>', body)
        if lang == 'en':
            body = body.replace('id="','id="en-').replace('href="#','href="#en-')
        template = template.replace('<!-- '+slot+' -->', body)
    if headings[0] != headings[1]:
        raise ValueError('Language sections must correspond')
    # Keep the guide usable as a single file, even outside the extracted kit.
    def image(match):
        data = (HERE / 'images' / match[1]).read_bytes()
        return 'src="data:image/png;base64,' + base64.b64encode(data).decode('ascii') + '"'
    return re.sub(r'src="images/([\w-]+\.png)"', image, template)


def labels(text):
    # Preserve identifiers, model revisions, embedded data and old project paths.
    for old, new in [
        ('MV Clip Workflow 10　','MV Clip Downloader 01　'),
        ('MV Clip Workflow 11　','MV Clip Generator 02　'),
        ('MV Clip 10','MV Clip Downloader'),('MV Clip 11 Local','MV Clip Generator Local'),
        ('MV Clip 11','MV Clip Generator'),('MV Clip <small>11</small>','MV Clip <small>Generator</small>'),
        ('CPU版10','CPU版01'),('GPU版11','GPU版02'),('GPU版 11','GPU版 02'),
        ('CPU 10','CPU 01'),('GPU 11','GPU 02'),('GPU notebook 11','GPU notebook 02'),
        ('10を再実行','01を再実行'),('10のファイル','01のファイル'),
        ('rerun 10','rerun 01'),('Rerun 10','Rerun 01'),('Colab 11','Colab 02'),
        ('Start_MV_Clip_11_Local.cmd',LAUNCHER),
        ('試作版はL4 / A100を対象とします。','L4 / A100に対応しています。'),
        ('試作版は40GiB以上を条件とします','40 GiB以上が必要です'),
        ('40+ GiB prototype guard','40+ GiB required'),
        ('試験用12が実行ごとに保存したフォルダー','旧版の実行別フォルダー'),
        ('試験用12の実行別フォルダー','旧版の実行別フォルダー'),
        ('dated trial outputs from notebook 12','dated outputs from older versions'),
        ('dated runs from notebook 12','dated runs from older versions'),
    ]:
        text = text.replace(old,new)
    return text


def notebook(builder, filename):
    result = builder.notebook()
    result['metadata'].setdefault('colab',{})['name'] = filename
    for cell in result['cells']:
        src = labels(''.join(cell['source']))
        if cell['cell_type']=='markdown':
            # Numbers also occur in batch sizes, file revisions and model names.
            src = re.sub(r'(?<!\d)10(?=で)', '01', src)
            src = re.sub(r'(?<!\d)11(?=で|の|は|と同じ)', '02', src)
            for old, new in [('CPU notebook 10','CPU notebook 01'),('in 10 and','in 01 and'),
                             ('in 11.', 'in 02.'),('Keep 11 open','Keep 02 open')]:
                src = src.replace(old, new)
            src = src.replace('従来の01・03・06・08','旧版の01・03・06・08')
        else:
            compile(src,filename,'exec')
        cell['source']=src.splitlines(keepends=True)
    if builder is gpu:
        for name, body in gpu.base.ref.dual.extract_bundle(result).items():
            if name.endswith('.py'):
                compile(body, name, 'exec')
    return result


def standard(folder):
    folder.mkdir()
    (folder/'manual.html').write_text(guide(),encoding='utf-8')
    prep = cpu.base.app_html().replace('<title>MV Clip Prep</title>', f'<title>MV Clip Prep {VERSION}</title>')
    (folder/'MV_Clip_Prep.html').write_text(prep,encoding='utf-8')
    for builder, filename in ((cpu, CPU),(gpu, GPU)):
        content = json.dumps(notebook(builder,filename),ensure_ascii=False,indent=2)
        (folder/filename).write_text(content+'\n',encoding='utf-8')
    plugin = cpu.base.plugin.package(folder/cpu.base.PLUGIN_ZIP)
    if 'v'+plugin['version'] != VERSION or local.VERSION != VERSION:
        raise ValueError('Plugin, notebooks and Windows package must share the release version')
    info = read('README.md').replace('@VERSION@',VERSION).replace('@PLUGIN@',plugin['version'])
    (folder/'README.md').write_text(info.replace('@ENGINE@',gpu.VERSION),encoding='utf-8')
    shutil.copyfile(HERE/'CHANGELOG.md', folder/'CHANGELOG.md')
    source = ROOT/'.agents/skills/plan-colab-mv'
    shutil.copyfile(source/'LICENSE',folder/'LICENSE')
    (folder/'examples').mkdir()
    for name in ('video-plan.example.json','video-plan.reference.example.json'):
        shutil.copyfile(source/'references'/name,folder/'examples'/('mv-'+name))


def windows(folder):
    # Build into a fresh directory so local settings, jobs and media cannot leak.
    local.build(folder)
    (folder/local.LAUNCHER).rename(folder/LAUNCHER)
    shutil.copyfile(ROOT/'.agents/skills/plan-colab-mv/LICENSE', folder/'LICENSE')
    prompts = folder/'DEFAULT_PROMPTS_JA_EN.txt'
    prompts.write_text(f'MV Clip Generator Local {VERSION} — デフォルトプロンプト / Default prompts\n'
                       +prompts.read_text('utf-8').split('\n',1)[1], encoding='utf-8')
    for rel in ('README_JA_EN.md','MODEL_LIST.md','app.py','local_connect.html','engine/form.html',
                'engine/select_session.py','engine/select_panel.html','engine/ltx25_runtime.py'):
        path=folder/rel
        body=labels(path.read_text(encoding='utf-8'))
        if rel=='README_JA_EN.md':
            body = body.replace('# MV Clip Generator Local\n', '# MV Clip Generator Local '+VERSION+'\n', 1)
        if rel.endswith('.py'):
            compile(body,rel,'exec')
        path.write_text(body,encoding='utf-8')


def pack(folder, archive):
    # Repacking the renamed Windows kit must retain the empty weight directories.
    names = [p for p in sorted(folder.rglob('*')) if p.is_file()]
    if (folder/LAUNCHER).is_file():
        names = [p for p in names if not p.is_relative_to(folder/'models')]
        names.extend(folder/d for d in local.MODEL_DIRS)
    with zipfile.ZipFile(archive,'w') as z:
        for p in names:
            # Do not leak checkout timestamps or local file permissions.
            entry = zipfile.ZipInfo(p.relative_to(folder).as_posix()+('/' if p.is_dir() else ''))
            entry.create_system = 3
            entry.external_attr = (0o40755 << 16 | 0x10) if p.is_dir() else 0o100644 << 16
            z.writestr(entry, b'' if p.is_dir() else p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() or len(z.namelist())!=len(names):
            raise ValueError(archive)


def build(out=OUTPUT):
    if not re.fullmatch(r'v\d+\.\d+\.\d+', VERSION):
        raise ValueError('Expected a final release version')
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        work = Path(temp)
        standard(work/VERSION)
        windows(work/'local')
        checksums = []
        for source, name in [(VERSION,STANDARD),('local',WINDOWS)]:
            archive = work/(name+'.zip')
            pack(work/source,archive)
            checksums.append(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name)
        (work/SUMS).write_text('\n'.join(checksums)+'\n', encoding='utf-8', newline='\n')
        for filename in (STANDARD+'.zip', WINDOWS+'.zip', SUMS):
            (work/filename).replace(out/filename)
            print(out/filename)
        for p in (work/VERSION).rglob('*'):
            if p.is_file():
                dest=out/p.relative_to(work)
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(p,dest)
    return out/VERSION


if __name__=='__main__':
    print(build()/'manual.html')
