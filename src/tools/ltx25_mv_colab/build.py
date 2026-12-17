"""Extend the current released form; never fork the GPU generation implementation."""
import argparse
import ast
import importlib.util
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import zipfile

HERE=Path(__file__).resolve().parent
NEXT=HERE.parents[1]
WORKSPACE=NEXT.parent
VERSION='0.7.0'
OUTPUT=WORKSPACE/'output'/'mv-clip-workflow'/('v'+VERSION)
CPU_NAME='01_Prepare_Models_CPU.ipynb'
GPU_NAME='02_Generate_Clips_GPU.ipynb'
CPU23_NAME='03_Prepare_Models_CPU_LTX23.ipynb'
GPU23_NAME='04_Generate_Clips_GPU_LTX23.ipynb'
DUAL_NAME='05_Generate_Clips_GPU_Dual.ipynb'
MANIFEST23=json.loads((HERE/'manifest23.json').read_text('utf-8'))
PLUGIN_ZIP='mv-clip-workflow.zip'


def replace_once(text, old, new):
    if text.count(old)!=1:
        raise ValueError('Base notebook changed; review extension hook: '+old[:80])
    return text.replace(old,new,1)


def load_builder(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base=load_builder('ltx_base_builder',HERE.parent/'ltx25_colab'/'build.py')
plugin=load_builder('mv_plugin_builder',HERE.parent/'package_mv_clip_workflow.py')


def fold_startup_guide(nb):
    # Keep the notebook title and both executable steps outside the saved fold.
    title, _, instructions = ''.join(nb['cells'][0]['source']).partition('\n\n')
    engine_title, _, requirements = ''.join(nb['cells'][1]['source']).partition('\n\n')
    if not instructions or not engine_title.startswith('# LTX ') or not requirements:
        raise ValueError('Cannot locate the MV and GPU startup guides')
    sections = [
        ('mv-intro', title + '\n'),
        ('mv-startup-guide', '## 初回準備・使い方 / Setup and usage guide\n'),
        ('mv-startup-text', instructions),
        ('mv-runtime-notes', '### GPUの要件と注意点 / GPU requirements\n\n' + requirements),
        ('mv-start-gpu', '## ① GPU環境を起動 / Start GPU runtime\n\n'
                         'L4 / A100 · ハイメモリ / High RAM · T4は自動解放 / T4 auto-release\n'),
    ]
    nb['cells'][:2] = [
        {'cell_type': 'markdown', 'id': key, 'metadata': {'id': key},
         'source': text.splitlines(keepends=True)} for key, text in sections]
    nb['metadata']['colab'].setdefault('collapsed_sections', []).insert(0, 'mv-startup-guide')


def fold_manual_input_guide(nb):
    cells = nb['cells']
    index = next(i for i, cell in enumerate(cells) if cell['cell_type'] == 'markdown'
                 and ''.join(cell['source']).startswith('## ② '))
    guide = cells[index]
    intro, marker, rest = ''.join(guide['source']).partition('1. **I2V')
    if not marker:
        raise ValueError('Cannot locate the manual input instructions in GPU step ②')
    guide['source'] = (intro.rstrip() + '\n\nフォーム上部で作品とカットを選んで適用し、'
                       '「MVクリップを生成」を押します。\n\nRun the form cell below, apply a project cut '
                       'in the upper panel, then press Generate MV clip.\n').splitlines(keepends=True)
    # Colab uses metadata.id for saved section state. The sibling heading keeps
    # the form's executable cell outside the collapsed section.
    sections = [('mv-manual-guide', '### 手動入力の説明 / Manual input guide\n'),
                ('mv-manual-text', marker + rest),
                ('mv-open-form', '### 生成フォームを開く / Open the form\n')]
    cells[index + 1:index + 1] = [
        {'cell_type': 'markdown', 'id': key, 'metadata': {'id': key},
         'source': text.splitlines(keepends=True)} for key, text in sections]
    nb['metadata']['colab'].setdefault('collapsed_sections', []).append('mv-manual-guide')


def cpu23_notebook():
    helpers='\n\n'.join(p.read_text('utf-8') for p in
        (base.HERE/'prepare.py',base.HERE/'maintenance.py',HERE/'prepare23.py'))
    setup='''#@title ① Driveに接続 / Connect Drive
DRIVE_ROOT = "/content/drive/MyDrive/LTX25_Colab" #@param {type:"string"}
''' + helpers + '\nMANIFEST_23 = ' + repr(MANIFEST23) + '\nprepare_folders(MANIFEST_23, DRIVE_ROOT)\n'
    check='''if "MANIFEST_23" not in globals():
    raise RuntimeError("先に①を実行してください / Run ① first")
'''
    links=['## 手動ダウンロード / Manual downloads',
           '①の後、各ファイルを表示のフォルダーへ同名で配置し、④へ進みます。サイズが違う既存ファイルは退避してから③を再実行してください。',
           'After ①, upload each file under its original name and run ④. Move any wrong-sized file aside before retrying ③.',
           '| File | GB | LTX25_Colab/models/ |','|---|---:|---|']
    for spec in MANIFEST23['files']:
        url=f"https://huggingface.co/{spec['repo_id']}/blob/{spec['revision']}/{spec['path']}"
        links.append(f"| [{spec['name']}]({url}) | {spec['bytes']/1e9:.2f} | {spec['folder']}/ |")
    return base.notebook([
        ('markdown',f'''# MV Clip Workflow — LTX 2.3 / v{VERSION} · モデル準備 / Prepare models

初回のみCPUで実行します。Driveに約41 GBのモデルと作品用の空き、一時ディスクに約22 GBの空きが必要です。2.5版と同じ **LTX25_Colab** を使います。2.5の導入や作品のコピーは不要です。

Use a CPU runtime once. Allow ~41 GB on Drive plus space for projects and ~22 GB of local temporary disk. The shared LTX25_Colab folder works with or without 2.5.

## ① 保存先を準備 / Create folders
'''),
        ('code',setup),
        ('markdown','''## ② 配布元と利用条件を確認 / Review model terms

[Lightricks LTX-2.3](https://huggingface.co/Lightricks/LTX-2.3) · [Kijai INT8 ConvRot / VAE / projection](https://huggingface.co/Kijai/LTX2.3_comfy) · [Stick9190 Gemma 3 12B IT INT8 ConvRot](https://huggingface.co/Stick9190/gemma-3-12b-it-int8-convrot) · [Gemma terms](https://ai.google.dev/gemma/terms)

旧試作版でテキストエンコーダー以外の5ファイルを配置済みなら、③で新しいテキストエンコーダーだけを追加します（約14.08 GB）。以前のエンコーダーはそのまま残せます。
If the other five files are already present, ③ adds only the new text encoder (~14.08 GB). You can keep the previous encoder.

利用条件を確認してから③を実行します。自動取得できない場合は末尾の手動手順を使えます。
Review the terms before running ③. See manual links below if automatic downloads fail.

## ③ 2.3用の6ファイルを取得 / Download six files for 2.3

新規取得分のSHA-256を確認し、1ファイルずつ保存します。中断後は①と③を再実行すると、配置済みでサイズが合うファイルを再利用します。
New downloads are verified by SHA-256. Rerun ① and ③ after interruption to reuse completed files of the expected size.
'''),
        ('code','#@title ③ モデルを取得 / Download models\n'+check+'download_23(MANIFEST_23, DRIVE_ROOT)\n'),
        ('markdown','## ④ サイズ確認とDrive保存確定 / Check sizes and finish saving\n'),
        ('code','#@title ④ 保存を確定 / Finish saving\n'+check+'''if check_23(MANIFEST_23, DRIVE_ROOT):
    finish_drive()
'''),
        ('markdown',f'''## ⑤ 動画生成へ / Generate clips

④の完了を待ち、「ランタイム → ランタイムを接続解除して削除」で終了し、`{GPU23_NAME}` を開きます。

Wait for ④ to finish, disconnect and delete the CPU runtime, then open `{GPU23_NAME}`.
'''),
        ('markdown','\n'.join(links)+'\n'),
    ],CPU23_NAME)


def mv_monitor(form):
    """Reuse the manual form's status elements above the cut-specific options."""
    start = form.index('  <div id="status"')
    status = form[start:form.index('  <div id="result"',start)]
    form = replace_once(form,status,'')
    start = form.index('  <details id="performance"')
    table = form[start:form.index('</details>',start)+len('</details>')]
    form = replace_once(form,table,'')
    table = replace_once(table,'id="performance" class="hidden"','id="performance"')
    table = replace_once(table,'<tbody id="performanceRows"></tbody>',
                         '<tbody id="mvMemory"></tbody><tbody id="performanceRows"></tbody><tfoot id="mvTotal"></tfoot>')
    form = replace_once(form,'<!-- mv monitor -->',status+table)
    start = form.index('  function renderPerformance(')
    form = replace_once(form,form[start:form.index('  function invalidatePreview()',start)],'')
    return replace_once(form,"const state = await call('status');",
                        "const state = await call('status',{memory:$('performance').open});")


def build_notebook(model='LTX25', *, trial=False):
    cpu_name,gpu_name,label={'LTX25':(CPU_NAME,GPU_NAME,'LTX 2.5'),
                             'LTX23':(CPU23_NAME,GPU23_NAME,'LTX 2.3')}[model]
    nb=base.gpu_notebook()
    cell=next(c for c in nb['cells'] if c['cell_type']=='code')
    source=''.join(cell['source'])
    tree=ast.parse(source)
    assignment=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_sources' for t in n.targets))
    bundle=ast.literal_eval(assignment.value)
    original=ast.get_source_segment(source,assignment.value)
    if model=='LTX23':
        bundle['manifest.json']=json.dumps(MANIFEST23,ensure_ascii=False)
        # Do not ship stale Studio loader defaults in the portable template.
        # Use the same model binding as the notebook's runtime.
        template=json.loads(bundle['workflow.json'])
        core=load_builder('mv_ltx_core',base.HERE/'core.py')
        bound=core.build_graph(template,MANIFEST23,dict(width=896,height=512,frames=96,generation_frames=97),
                               'input','',0,'output')
        for key in ('271:215','271:216'):
            template[key]=bound[key]
        bundle['workflow.json']=json.dumps(template,ensure_ascii=False,indent=2)
        for filename in ('form.html','ltx25_tiled_decode.py','ltx25_guide.py'):
            bundle[filename]=bundle[filename].replace('LTX 2.5',label).replace('[LTX25]','[LTX23]')
    form=bundle['form.html']
    anchor='  <fieldset class="modes"><legend data-i18n="mode">'
    form=replace_once(form,anchor,(HERE/'panel.html').read_text('utf-8')+'\n'+anchor)
    form=replace_once(form,'<!-- render preview -->',(HERE/'preview.html').read_text('utf-8'))
    form=mv_monitor(form)
    bundle['mv_preview.py']=(HERE/'mv_preview.py').read_text('utf-8')
    form=replace_once(form,"v.tiled = $('tiled').checked; return v;","v.tiled = $('tiled').checked; v.method = $('methodChoice').value; v.method_default=projectMethod; v.method_folder=$('mvProject').value; if(mvContext) v.mv_context=mvContext; return v;")
    form=replace_once(form,'if (rangeRevision === rangeAtRequest) {','if (rangeRevision === rangeAtRequest && !mvContext) {')
    form=replace_once(form,'const blocked = uploading','const blocked = !!mvBatch || uploading')
    form=replace_once(form,"    $('cancel').disabled = !busy || blocked;",
        "    showMethod();\n    $('mvGenerate').disabled = busy || blocked || !mvContext;\n"
                      "    $('mvReset').disabled = busy || blocked || !$('mvCut').value;\n"
                      "    for(const b of batchButtons)b.disabled=busy||blocked||!$('mvCut').value;\n"
                      "    $('mvDrain').disabled=!mvBatch||mvBatch.stop;\n"
                      "    $('cancel').disabled = !busy || requesting || finished || (!mvBatch && blocked);")
    form=replace_once(form,"await call(action, values()); seenResult", "if (mvBatch && (mvBatch.stop || !root.isConnected)) { requesting=false; disable(false); return; }\n      await call(action, values()); seenResult")
    form=replace_once(form,"if (!state.busy && previewAttempt", "if (!mvBatch && !$('renderViewer').open && !state.busy && previewAttempt")
    form=replace_once(form,"disable(true); await poll();\n    } catch(error)", "disable(true); await poll(); return true;\n    } catch(error)")
    form=replace_once(form,"lastState = state; disable(state.busy);",
                      "lastState = state; disable(state.busy); if (!requesting) mvProgress(state);")
    form=replace_once(form,"requesting = false; disable(false); fail(error); }\n  }\n  for (const kind",
                      "requesting = false; disable(false); fail(error); if(action==='mv_generate') mvSetNotice('localError',error.message); }\n  }\n  for (const kind")
    form=replace_once(form,"    }\n  }\n  function resultView(result)", """      if(result.mv_clip) $('saveInfo').textContent=text[language][result.video_saved?'videoSaved':'videoPending'];
      $('retrySave').textContent = result.mv_clip ? text[language].mvRetry : text[language].retrySave;
    }
  }
  function resultView(result)""")
    panel=(HERE/'panel.js').read_text('utf-8').replace('__MV_VERSION__', VERSION)
    panel=replace_once(panel,'  let mvBatch = null;', '  let mvBatch = null;\n'+(HERE/'preview.js').read_text('utf-8'))
    form=replace_once(form,"    showMethod();","    renderViewer.sync();\n    showMethod();")
    form=replace_once(form,"try { await call('finish');", "try { renderViewer.close(); await call('finish');")
    form=replace_once(form,'  localize(); poll();',panel+'\n  localize(); poll();')
    bundle.update({'form.html':form,'mv_contract.py':(HERE/'contract.py').read_text('utf-8'),'mv_runtime.py':(HERE/'mv_runtime.py').read_text('utf-8')})
    source=replace_once(source,'from ltx25_runtime import ColabApp','from mv_runtime import MVColabApp as ColabApp')
    source=replace_once(source,'/content/ltx25_colab/app_v','/content/ltx25_colab/app_mv_v')
    source=replace_once(source,'_LTX25.initialize()', 'if not hasattr(_LTX25, "listing"):\n    raise RuntimeError("このランタイムは通常版です。専用版を新しいランタイムで開いてください / Open the MV notebook in a fresh runtime")\n_LTX25.initialize()')
    source=replace_once(source,'_LTX25.initialize()',f'''if getattr(_LTX25, "model_tag", None) != "{model}" or not getattr(_LTX25, "supports_full8", False) or not hasattr(_LTX25, "render_reader"):
    raise RuntimeError("別モデルまたは旧版のランタイムです。新規に接続してください / Connect a fresh runtime for this model and version")
_LTX25.initialize()''')
    bundle['drive_transfer.py']=(HERE/'drive_transfer.py').read_text('utf-8')
    if not trial:
        bundle['drive_models.py']=(HERE/'drive_models.py').read_text('utf-8')
        source=replace_once(source,'DRIVE_ROOT = "', '''#@markdown **モデルの高速読み込みを使用する（推奨） / Fast model loading (recommended)**
FAST_MODEL_LOADING = True #@param {type:"boolean"}
#@markdown Drive接続後、同じアカウントで追加認証してください。オフの場合はDriveから直接読み込みます。 / Authorize the same account again after mounting. Uncheck to use Drive directly.
DRIVE_ROOT = "''')
        source=replace_once(source,'/app_mv_v','/app_mv_fast_v')
        source=replace_once(source,'_LTX25.initialize()', '''if not hasattr(_LTX25, "install_environment") or hasattr(_LTX25, "trial"):
    raise RuntimeError("新しいランタイムで開いてください / Use a fresh runtime")
from drive_models import ModelLoader
from ltx25_runtime import MANIFEST
if not hasattr(_LTX25, "model_loader"):
    _LTX25.model_loader = ModelLoader(_LTX25, MANIFEST, FAST_MODEL_LOADING)
elif _LTX25.model_loader.enabled != FAST_MODEL_LOADING:
    raise RuntimeError("読み込み方法の変更は、保存を確定して新規ランタイムで行ってください / Finish saving and use a fresh runtime to change loading mode")
_LTX25.initialize(model_loader=_LTX25.model_loader)''')
    source=replace_once(source,original,repr(bundle))
    cell['source']=source.splitlines(keepends=True)
    for guide in nb['cells']:
        if guide['cell_type']=='code' and guide is not cell:
            guide['source']=[line.replace('or not _LTX25.ready:',f'or getattr(_LTX25, "model_tag", None) != "{model}" or not getattr(_LTX25, "supports_full8", False) or not _LTX25.ready:') for line in guide['source']]
        if guide['cell_type']!='markdown':
            continue
        body=''.join(guide['source']).replace('LTX 2.5',label)
        if body.startswith('## 保存・終了'):
            body=body.replace('生成に成功すると、','上段の「MVクリップを生成」は作品フォルダーの renders/ にテイク番号付きMP4を保存します。下段の「動画を生成」で成功すると、',1)
            body=body.replace('Successful generations automatically','The upper Generate MV clip button saves a numbered MP4 to the project’s renders/ folder. Successful runs with the lower Generate video button automatically',1)
        guide['source']=body.splitlines(keepends=True)
    fold_manual_input_guide(nb)
    intro=f'''# MV Clip Workflow — {label} / v{VERSION}

初回は同梱の `{cpu_name}` でモデルの保存を完了してから、このGPUノートブックを開きます。
2.3版と2.5版は作品・下書き・生成済み判定を共有します。切り替え時は保存確定後にランタイムを削除してください。同じ作品を同時に生成しないでください。
MP4には `{model}` が入り、上段のテイク番号は両版で通算します。
MV Clip Prepで作った作品フォルダー全体を `マイドライブ/LTX25_Colab/` にアップロードしてください。
フォーム上部で一覧を更新し、作品→カット→適用→MVクリップを生成の順に進みます。
上段は `作品/renders/` 直下にMP4を保存します。進捗は `作品/progress/` です。
下段の「動画を生成」は適用中のカットでも従来の `output/` に素材・設定・ZIPと一緒に保存します。企画JSONは変更しません。
プロンプト等の編集はカット切替時に保存し、同じ企画の再選択時に復元します。
上段の「作品の標準生成方式」は初期値が8＋3です。下段の「このカットの生成方式」で「標準に従う」、8＋3、フル8を選びます。明示した方式は作品の標準を変えても固定されます。変更は適用中のカットに保存され、バッチでもカットごとに復元します。未設定と「元の設定をロード」は作品の標準に従います。旧版の下書きでは8＋3を標準に従う設定、フル8を個別指定として扱います。F8のMP4にはモデル名の後に `_F8_` が入ります。

作品・カット選択でモデルの追加読込、アンロード、再起動は行いません。素材の一括読込も行いません。
**従来の12秒超の生成前再起動ルールは維持しています。**
上段の「生成済みクリップをプレビュー」を開くと、renders の全テイクを選んで再生できます。本編の連続再生は各カットの最新テイクを使います。新しい動画は「動画一覧を更新」で反映します。生成中は先読みを休止します。

For first-time setup, finish saving models with the included `{cpu_name}`, then open this GPU notebook.
Both versions share projects, drafts, completion and take numbers. MP4 names include `{model}`. Finish saving and delete the runtime before switching. Use one runtime per project at a time.
Upload the entire prepared MV folder to My Drive/LTX25_Colab. Refresh, select a project and cut, apply, then generate.
Generate MV clip saves one MP4 directly in renders. Progress and drafts use progress. The lower Generate video button saves the full package in output.
Set the project default method above (initially 8 + 3). Below, choose Use default, 8 + 3 or Full 8 for the applied cut. Explicit choices stay fixed when the default changes. Changing the method saves it to the applied cut. Batches restore each cut's method. Unset cuts and Load original settings follow the project default. Legacy 8 + 3 drafts inherit the default. Legacy Full 8 drafts stay fixed. F8 MP4 names include `_F8_` after the model.
Navigation does not load/unload models or preload media. The existing restart policy for clips over 12 seconds is unchanged.
Open “Preview rendered clips” to play individual takes or the latest take of each main cut in sequence. Refresh videos to include new files. Prefetch pauses during generation.
'''
    if model=='LTX23':
        intro+='''
**Stick9190 · Gemma 3 12B IT INT8 ConvRot** を使用します。旧試作版から更新する場合は、先に新しいCPU版を実行し、新規ランタイムでこのGPU版を開いてください。
This build uses Stick9190 Gemma 3 12B IT INT8 ConvRot. When upgrading from the earlier preview, run the updated CPU notebook first, then start this notebook in a fresh runtime.
'''
    if not trial:
        intro+='''
**バッチ生成**　「末尾で先頭に戻る」をオンにすると、選択位置より前も一度だけ確認します。「生成済みも再生成」をオンにすると、生成済みのカットも含めて新しいテイクを保存します。既存のMP4は残ります。両方オンでも各カットは1回までです。

Enable “Wrap to start” to include earlier cuts once. “Regenerate completed cuts” includes existing takes and saves new MP4s without overwriting previous files. Each ready cut runs at most once per batch.

**① 高速読み込み（標準オン）**　Drive接続後に同じGoogleアカウントで追加認証します。環境構築と並行してこの版の全モデル（約40～41 GB）を一時ディスクに転送します。認証できない場合や転送失敗時も、検査済みの組はそのまま使い、残りはDriveから読み込みます。①の最後に参照先を表示します。オフにすると追加認証はありません。設定変更は新しいランタイムで行います。

**① Fast loading (on by default)** uses additional authorization with the same account. While setting up, Colab copies this version’s models (~40–41 GB) to temporary disk. Verified groups stay local. Unavailable groups use Drive directly. Check the locations printed in ①. Uncheck for direct loading without extra authorization. Use a fresh runtime to change modes.
'''
    nb['cells'].insert(0,{'cell_type':'markdown','metadata':{},'id':'mv-intro','source':intro.splitlines(keepends=True)})
    if not trial:
        fold_startup_guide(nb)
    nb['metadata']['colab']['name']=gpu_name
    return gpu_name,nb,form


def app_html(*, with_guide=True):
    app=NEXT/'mv_clip_prep'
    import re
    scripts=[(NEXT/'browser_editor'/'recent-folder.js').read_text('utf-8')]
    for filename in ('contract.js','files.js','sequence-preview.js','app.js'):
        text=(app/filename).read_text('utf-8')
        text=re.sub(r'^import .*?;\n','',text,flags=re.M)
        text=re.sub(r'\bexport (?=(?:async )?function|const )','',text)
        scripts.append(text)
    html=(app/'index.html').read_text('utf-8').replace('<link rel="stylesheet" href="style.css">','<style>'+(app/'style.css').read_text('utf-8')+'</style>')
    html=html.replace('<script type="module" src="app.js"></script>','<script type="module">\n'+ '\n'.join(scripts)+'\n</script>')
    guide='<a class="audio-ref" href="manual.html" data-t="guide"></a>' if with_guide else ''
    return html.replace('<!-- solution-guide -->',guide)


def build():
    OUTPUT.mkdir(parents=True,exist_ok=True)
    _,gpu,_=build_notebook()
    _,gpu23,_=build_notebook('LTX23')
    dual=load_builder('mv_dual_colab',HERE.parent/'ltx_mv_dual'/'build_colab.py')
    assert dual.NAME==DUAL_NAME
    cpu=base.cpu_notebook(CPU_NAME,GPU_NAME)
    with TemporaryDirectory(dir=OUTPUT.parent) as stage:
        site=Path(stage)
        for name,nb in [(CPU_NAME,cpu),(GPU_NAME,gpu),(CPU23_NAME,cpu23_notebook()),(GPU23_NAME,gpu23),
                        (DUAL_NAME,dual.build_notebook())]:
            (site/name).write_text(json.dumps(nb,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        plugin.package(site/PLUGIN_ZIP)
        (site/'index.html').write_text(app_html(),encoding='utf-8')
        (site/'.nojekyll').touch()
        shutil.copyfile(HERE/'manual.html',site/'manual.html')
        shutil.copyfile(HERE/'README_JA_EN.md',site/'README.md')
        notes=WORKSPACE if NEXT.name=='src' else HERE
        shutil.copyfile(notes/'CHANGELOG.md',site/'CHANGELOG.md')
        planner=NEXT/'.agents/skills/plan-colab-mv'
        shutil.copyfile(planner/'LICENSE',site/'LICENSE')
        shutil.copyfile(planner/'references/video-plan.example.json',site/'mv-video-plan.example.json')
        archive=OUTPUT.parent/('MV_Clip_Workflow_v'+VERSION+'.zip')
        files=sorted(site.iterdir())
        temporary_archive=site/archive.name
        with zipfile.ZipFile(temporary_archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in files:
                z.write(path,path.name)
        for path in files:
            shutil.copyfile(path,OUTPUT/path.name)
        temporary_archive.replace(archive)
    return OUTPUT


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--prep-only',type=Path,metavar='HTML',help='Build the standalone offline Prep app')
    parser.add_argument('--repository',type=Path,help='Create a new standalone repository directory')
    parser.add_argument('--refresh-pages',action='store_true',help='Rebuild docs/ in the standalone checkout')
    args=parser.parse_args()
    if args.prep_only:
        if args.repository or args.refresh_pages or args.prep_only.suffix.lower()!='.html':
            parser.error('--prep-only requires a separate .html destination')
        args.prep_only.parent.mkdir(parents=True,exist_ok=True)
        args.prep_only.write_text(app_html(with_guide=False),encoding='utf-8')
        print(args.prep_only)
        raise SystemExit
    site=build()
    if args.repository:
        from repository import export_repository
        export_repository(args.repository,site,NEXT,plugin)
    if args.refresh_pages:
        if NEXT.name!='src' or not (WORKSPACE/'docs'/'index.html').is_file():
            parser.error('--refresh-pages requires the standalone checkout')
        from repository import copy_site
        copy_site(site,WORKSPACE/'docs')
    print(site)
