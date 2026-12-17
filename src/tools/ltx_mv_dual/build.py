"""Assemble the dual-engine Windows trial from the two MV notebook bundles."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXED = HERE.parent / 'ltx25_mv_local'
OUTPUT = HERE.parents[2] / 'output/ltx-mv-dual/LTX_MV_Dual_Local_v0.2.0'


def bind_reference(mv, main):
    """Use the same per-cut state, form and work hooks in the two reference trials."""
    replace = mv.replace_once
    main['mv_runtime.py'] = replace(main['mv_runtime.py'], "('engine','prompt','seed',",
                                    "('reference','engine','prompt','seed',")
    main['mv_runtime.py'] = replace(main['mv_runtime.py'], "        atomic_json(path,record)",
        "            if 'reference' in ctx: record['last_success']['reference'] = ctx['reference']\n"
        "        atomic_json(path,record)")
    form = replace(main['form.html'], '  <fieldset class="modes"><legend data-i18n="mode">',
                   (HERE/'reference.html').read_text('utf-8')+'\n  <fieldset class="modes"><legend data-i18n="mode">')
    form = replace(form, 'engineValues(v);', 'engineValues(v); v.reference=referenceValues();')
    form = replace(form, 'applyEngine(v);', 'applyEngine(v); applyReference(v);')
    form = replace(form, 'mvCuts=info?.cuts||[];', 'mvCuts=info?.cuts||[]; listReferences(folder,info);')
    main['form.html'] = form.replace('showEngine();', 'showEngine(); showReference();')
    main['ltx25_runtime.py'] = replace(main['ltx25_runtime.py'],
        '            (directory / "workflow.api.json").write_text(',
        '            self.apply_reference(graph, plan, values, directory)\n'
        '            (directory / "workflow.api.json").write_text(')
    main['ltx25_runtime.py'] = replace(main['ltx25_runtime.py'], '            if plan["audio_mode"] == "file":\n                included.insert',
        '            if "reference" in plan:\n'
        '                settings["effective_prompt"] = graph["231"]["inputs"]["text"]\n'
        '                included.insert(1, directory / "reference.png")\n'
        '            if plan["audio_mode"] == "file":\n                included.insert')


def build(output=OUTPUT):
    spec = importlib.util.spec_from_file_location('dual_colab', HERE/'build_colab.py')
    dual = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dual)
    mv, _, main = dual.assemble()
    bind_reference(mv, main)
    local = mv.load_builder('local_builder', HERE.parent / 'ltx25_local/build.py')
    files = {name: FIXED/name for name in ('folder_picker.py', 'local-panel.js', 'nvml_probe.py')}
    files.update({'local_app.py': local.HERE/'app.py', 'mv_app.py': FIXED/'app.py'})
    files.update({name: HERE/name for name in ('app.py', 'reference.py', 'dual.js', 'reference.js', 'local.js', 'README_JA_EN.md')})
    local.package_bundle(main, output, files, 'Start_LTX_MV_Dual.cmd', expected_model='LTX25',
                         heading='LTX 2.5 / 2.3 MV Dual Local')
    return output


if __name__ == '__main__':
    build()
