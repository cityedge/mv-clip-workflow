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
VERSION='0.2.10'
OUTPUT=WORKSPACE/'output'/'mv-clip-workflow'/('v'+VERSION)
CPU_NAME='01_Prepare_Models_CPU.ipynb'
GPU_NAME='02_Generate_Clips_GPU.ipynb'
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


def build_notebook():
    nb=base.gpu_notebook()
    cell=next(c for c in nb['cells'] if c['cell_type']=='code')
    source=''.join(cell['source'])
    tree=ast.parse(source)
    assignment=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_sources' for t in n.targets))
    bundle=ast.literal_eval(assignment.value)
    original=ast.get_source_segment(source,assignment.value)
    form=bundle['form.html']
    anchor='  <fieldset class="modes"><legend data-i18n="mode">'
    form=replace_once(form,anchor,(HERE/'panel.html').read_text('utf-8')+'\n'+anchor)
    form=replace_once(form,"v.tiled = $('tiled').checked; return v;","v.tiled = $('tiled').checked; if(mvContext) v.mv_context=mvContext; return v;")
    form=replace_once(form,'if (rangeRevision === rangeAtRequest) {','if (rangeRevision === rangeAtRequest && !mvContext) {')
    form=replace_once(form,'const blocked = uploading','const blocked = !!mvBatch || uploading')
    form=replace_once(form,"    $('cancel').disabled = !busy || blocked;",
                      "    $('mvGenerate').disabled = busy || blocked || !mvContext;\n"
                      "    $('mvReset').disabled = busy || blocked || !$('mvCut').value;\n"
                      "    for(const b of batchButtons)b.disabled=busy||blocked||!$('mvCut').value;\n"
                      "    $('mvDrain').disabled=!mvBatch||mvBatch.stop;\n"
                      "    $('cancel').disabled = !busy || requesting || finished || (!mvBatch && blocked);")
    form=replace_once(form,"await call(action, values()); seenResult", "if (mvBatch && (mvBatch.stop || !root.isConnected)) { requesting=false; disable(false); return; }\n      await call(action, values()); seenResult")
    form=replace_once(form,"if (!state.busy && previewAttempt", "if (!mvBatch && !state.busy && previewAttempt")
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
    form=replace_once(form,'  localize(); poll();',(HERE/'panel.js').read_text('utf-8')+'\n  localize(); poll();')
    bundle.update({'form.html':form,'mv_contract.py':(HERE/'contract.py').read_text('utf-8'),'mv_runtime.py':(HERE/'mv_runtime.py').read_text('utf-8')})
    source=replace_once(source,'from ltx25_runtime import ColabApp','from mv_runtime import MVColabApp as ColabApp')
    source=replace_once(source,'/content/ltx25_colab/app_v','/content/ltx25_colab/app_mv_v')
    source=replace_once(source,'_LTX25.initialize()', 'if not hasattr(_LTX25, "listing"):\n    raise RuntimeError("このランタイムは通常版です。専用版を新しいランタイムで開いてください / Open the MV notebook in a fresh runtime")\n_LTX25.initialize()')
    source=replace_once(source,original,repr(bundle))
    cell['source']=source.splitlines(keepends=True)
    for guide in nb['cells']:
        if guide['cell_type']!='markdown':
            continue
        body=''.join(guide['source'])
        if body.startswith('## 保存・終了'):
            body=body.replace('生成に成功すると、','上段の「MVクリップを生成」は作品フォルダーの renders/ にテイク番号付きMP4を保存します。下段の「動画を生成」で成功すると、',1)
            body=body.replace('Successful generations automatically','The upper Generate MV clip button saves a numbered MP4 to the project’s renders/ folder. Successful runs with the lower Generate video button automatically',1)
        guide['source']=body.splitlines(keepends=True)
    fold_manual_input_guide(nb)
    intro=f'''# MV Clip Workflow — LTX 2.5 / v{VERSION}

初回は同梱の `{CPU_NAME}` でモデルの保存を完了してから、このGPUノートブックを開きます。
MV Clip Prepで作った作品フォルダー全体を `マイドライブ/LTX25_Colab/` にアップロードしてください。
フォーム上部で一覧を更新し、作品→カット→適用→MVクリップを生成の順に進みます。
上段は `作品/renders/` 直下にMP4を保存します。進捗は `作品/progress/` です。
下段の「動画を生成」は適用中のカットでも従来の `output/` に素材・設定・ZIPと一緒に保存します。企画JSONは変更しません。
プロンプト等の編集はカット切替時に保存し、同じ企画の再選択時に復元します。

作品・カット選択でモデルの追加読込、アンロード、再起動は行いません。素材の一括読込も行いません。
**従来の12秒超の生成前再起動ルールは維持しています。** フォーム追加のメモリは小さなJSON・文字列だけです。

For first-time setup, finish saving models with the included `{CPU_NAME}`, then open this GPU notebook.
Upload the entire prepared MV folder to My Drive/LTX25_Colab. Refresh, select a project and cut, apply, then generate.
Generate MV clip saves one MP4 directly in renders. Progress and drafts use progress. The lower Generate video button saves the full package in output.
Navigation does not load/unload models or preload media. The existing restart policy for clips over 12 seconds is unchanged.
'''
    nb['cells'].insert(0,{'cell_type':'markdown','metadata':{},'id':'mv-intro','source':intro.splitlines(keepends=True)})
    nb['metadata']['colab']['name']=GPU_NAME
    return GPU_NAME,nb,form


def app_html():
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
    return html.replace('<!-- solution-guide -->','<a class="audio-ref" href="manual.html" data-t="guide"></a>')


def build():
    OUTPUT.mkdir(parents=True,exist_ok=True)
    _,gpu,_=build_notebook()
    cpu=base.cpu_notebook(CPU_NAME,GPU_NAME)
    with TemporaryDirectory(dir=OUTPUT.parent) as stage:
        site=Path(stage)
        for name,nb in [(CPU_NAME,cpu),(GPU_NAME,gpu)]:
            (site/name).write_text(json.dumps(nb,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        plugin.package(site/PLUGIN_ZIP)
        (site/'index.html').write_text(app_html(),encoding='utf-8')
        (site/'.nojekyll').touch()
        shutil.copyfile(HERE/'manual.html',site/'manual.html')
        shutil.copyfile(HERE/'README_JA_EN.md',site/'README.md')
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
    parser.add_argument('--repository',type=Path,help='Create a new standalone repository directory')
    parser.add_argument('--refresh-pages',action='store_true',help='Rebuild docs/ in the standalone checkout')
    args=parser.parse_args()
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
