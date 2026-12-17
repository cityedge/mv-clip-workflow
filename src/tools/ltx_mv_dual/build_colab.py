"""Build the dual-engine Colab notebook and share its model wiring with local tests."""
import ast
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = '05_Generate_Clips_GPU_Dual.ipynb'
OUTPUT = HERE.parents[2]/'output/mv-clip-workflow/dual'/NAME


def extract_bundle(notebook):
    code = next(''.join(c['source']) for c in notebook['cells'] if c['cell_type']=='code')
    return ast.literal_eval(next(n.value for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Assign)
                                 and any(isinstance(t, ast.Name) and t.id=='_sources' for t in n.targets)))


def assemble():
    spec = importlib.util.spec_from_file_location('mv_builder', HERE.parent / 'ltx25_mv_colab/build.py')
    mv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mv)
    replace = mv.replace_once
    _, notebook, _ = mv.build_notebook('LTX25')
    main = extract_bundle(notebook)
    alt = extract_bundle(mv.build_notebook('LTX23')[1])
    for name in ('ltx25_core.py', 'ltx25_runtime.py', 'mv_runtime.py', 'mv_contract.py'):
        if main[name] != alt[name]:
            raise ValueError('Review model-specific implementation: ' + name)
    if json.loads(alt['manifest.json'])['model'] != 'LTX23':
        raise ValueError('Missing 2.3 bundle')
    for name in ('workflow.json', 'manifest.json'):
        main['23_' + name] = alt[name]
    # Bind graph, settings and draft to this worker without changing either released notebook.
    runtime = replace(main['ltx25_runtime.py'], 'build_graph(TEMPLATE, MANIFEST, plan,',
                      'build_graph(self.engine_template, self.engine_manifest, plan,')
    runtime = replace(runtime, 'settings = {"version": MANIFEST', 'settings = {"version": self.engine_manifest')
    main['ltx25_runtime.py'] = replace(runtime, '"models": MANIFEST,', '"models": self.engine_manifest,')
    main['mv_runtime.py'] = replace(main['mv_runtime.py'], "for k in ('prompt','seed',",
                                    "for k in ('engine','prompt','seed',")
    form = main['form.html'].replace('<h2>LTX 2.5', '<h2>LTX 2.5 / 2.3')
    for anchor, name in [('<!-- project engine -->', 'default.html'), ('<!-- cut engine -->', 'engine.html')]:
        form = replace(form, anchor, (HERE/name).read_text('utf-8'))
    form = replace(form, '<!-- engine status -->', '<p class="small" role="status" id="engineStatus"></p>')
    form = replace(form, 'v.method = ', 'engineValues(v); v.method = ')
    form = replace(form, "// project engine defaults", "projectEngine=info?.engine_default||'LTX25';")
    form = replace(form, "// clear engine override", "$('engineChoice').value='inherit';")
    form = replace(form, 'mode=v.mode;audioMode=v.audio_mode;', 'applyEngine(v);mode=v.mode;audioMode=v.audio_mode;')
    form = replace(form, 'mvSetNotice(mvPhase,mvDetail);', 'showEngine();mvSetNotice(mvPhase,mvDetail);')
    form = replace(form, "    $('mvGenerate').disabled = busy",
                   "    showEngine();\n    $('mvGenerate').disabled = busy")
    # The local form script initializes projectEngine just before localize().
    form = replace(form, "  mvRender();\n\n  localize(); poll();", "  localize(); poll();")
    main['form.html'] = form
    main['dual_engine.py'] = (HERE/'dual_engine.py').read_text('utf-8')
    return mv, notebook, main


def build_notebook():
    mv, nb, bundle = assemble()
    replace = mv.replace_once
    bundle['colab_app.py'] = (HERE/'colab_app.py').read_text('utf-8')
    script = '\n'.join((HERE/name).read_text('utf-8') for name in ('dual.js','colab.js'))
    bundle['form.html'] = replace(bundle['form.html'], '  localize(); poll();', script.replace('__MV_VERSION__',mv.VERSION)+'\n  localize(); poll();')

    # Validate both loader types on every fresh start, including manual restarts.
    runtime = replace(bundle['ltx25_runtime.py'], '            classes = {n["class_type"] for mode in',
                      '            from dual_engine import PROFILES\n'
                      '            classes = {n["class_type"] for manifest, template in PROFILES.values() for mode in')
    runtime = replace(runtime, 'build_graph(TEMPLATE, MANIFEST, {**plan,', 'build_graph(template, manifest, {**plan,')
    bundle['ltx25_runtime.py'] = replace(runtime, 'model_tag = getattr(self, "model_tag", None)',
                                        'model_tag = self.generation_tag')
    if bundle['mv_runtime.py'].count('self.model_tag') != 3:
        raise ValueError('Review take and progress tagging before rebuilding #05')
    bundle['mv_runtime.py'] = bundle['mv_runtime.py'].replace('self.model_tag','self.generation_tag')

    cells = {c['id']:c for c in nb['cells']}
    def update(key, text):
        cells[key]['source'] = text.splitlines(keepends=True)

    setup = ''.join(cells['ltx25-01']['source'])
    assignment = next(n for n in ast.walk(ast.parse(setup)) if isinstance(n, ast.Assign)
                      and any(isinstance(t,ast.Name) and t.id=='_sources' for t in n.targets))
    old = ast.get_source_segment(setup, assignment.value)
    setup = replace(setup, '/app_mv_fast_v', '/app_mv_dual_v')
    setup = replace(setup, 'from mv_runtime import MVColabApp as ColabApp',
                    'from colab_app import DualColabApp as ColabApp')
    setup = replace(setup, '\nfrom ltx25_runtime import MANIFEST\n',
                    '\nfrom colab_app import combined_manifest\n')
    setup = replace(setup, 'ModelLoader(_LTX25, MANIFEST, FAST_MODEL_LOADING)',
                    'ModelLoader(_LTX25, combined_manifest(), FAST_MODEL_LOADING)')
    setup = replace(setup, '#@markdown **モデルの高速読み込み',
                    '#@markdown **#05 · #01 と #03 のモデルが必要です / Requires models from both #01 and #03**\n'
                    '#@markdown LTX 2.5 + 2.3 · 11 files · 80.4 GB + 12 GiB reserve\n'
                    '#@markdown **モデルの高速読み込み')
    setup = replace(setup, '!= "LTX25"', '!= "DUAL"')
    update('ltx25-01', replace(setup, old, repr(bundle)))
    update('ltx25-03', replace(''.join(cells['ltx25-03']['source']), '!= "LTX25"', '!= "DUAL"'))
    update('mv-intro', f'# MV Clip Workflow #05 — LTX 2.5 / 2.3 · Dual GPU / v{mv.VERSION}\n')
    update('mv-startup-text', (HERE/'colab_guide.md').read_text('utf-8'))
    manual = replace(''.join(cells['mv-manual-text']['source']), '12秒以内と、新しく起動したエンジンでの最初の生成には、この再起動を入れません。',
                     '12秒以内でもモデルを変更した場合は切り替えのために再起動します。起動直後の初回生成では再起動しません。')
    update('mv-manual-text', replace(manual, 'Clips up to 12 seconds and the first generation on a newly started engine skip this restart.',
                                    'Switching models restarts the engine even for short clips. A freshly started engine skips the restart.'))
    update('ltx25-02', '''## ② 動画を作る / Create a clip

作品の標準エンジンを上段で選び、カットを適用します。個別指定は下段で行います。バッチはカット順です。既定では未生成だけを処理します。

Select the project default above, apply a cut and optionally override below. Batches follow cut order.
''')
    nb['metadata']['colab']['name'] = NAME
    return nb


def build(path=OUTPUT):
    nb = build_notebook()
    for c in nb['cells']:
        if c['cell_type']=='code':
            compile(''.join(c['source']), c['id'], 'exec')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(nb,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return path


if __name__=='__main__':
    print(build())
