"""Shared per-project and per-cut engine selection for Colab and Windows."""
from pathlib import Path

import ltx25_runtime as runtime
from mv_runtime import atomic_json
from mv_contract import inside, load_json

HERE = Path(runtime.__file__).resolve().parent
PROFILES = {
    'LTX25': (runtime.MANIFEST, runtime.TEMPLATE),
    'LTX23': (load_json(HERE/'23_manifest.json'), load_json(HERE/'23_workflow.json')),
}


def resolve(choice, default):
    tag = default if choice == 'inherit' else choice
    if tag not in PROFILES:
        raise ValueError('エンジン指定が不正です / Invalid engine')
    return tag


class DualEngine:
    initial_engine = 'LTX25'
    generation_tag = 'LTX25'

    def default_engine(self, folder, change=None):
        if not folder:
            return self.initial_engine
        root, plan = self.project(folder)
        path = inside(root, 'progress/engine.default.json')
        if change is not None:
            if change not in PROFILES:
                raise ValueError('エンジン指定が不正です / Invalid engine')
            atomic_json(path, dict(project_id=plan['project_id'], engine=change))
        if path.is_file():
            saved = load_json(path)
            if saved.get('project_id') == plan['project_id']:
                return resolve(saved['engine'], self.initial_engine)
        return self.initial_engine

    def scene(self, folder, cut_id, *, reset_draft=False):
        v = super().scene(folder, cut_id, reset_draft=reset_draft)
        v.setdefault('engine', 'inherit')
        v['engine_default'] = self.default_engine(folder)
        return v

    def dispatch(self, action, values=None):
        if action not in ('engine_default', 'mv_cuts', 'generate', 'mv_generate', 'mv_draft'):
            return super().dispatch(action, values)
        v = dict(values or {})
        with self.lock:
            if action == 'engine_default':
                if not self.ready or self.state['busy'] or self.pending_save or not v.get('folder'):
                    raise RuntimeError('接続し処理完了後に作品を選択 / Connect, wait for idle and select a project')
                return self.default_engine(v['folder'], v['engine'])
            if action == 'mv_cuts':
                return dict(super().dispatch(action, v), engine_default=self.default_engine(v['folder']))
            ctx = v.get('mv_context') or {}
            folder = ctx.get('folder') or v.get('engine_folder')
            choice = v.get('engine', 'inherit')
            default = self.default_engine(folder)
            tag = resolve(choice, default)
            if action != 'mv_draft' and choice == 'inherit' and v.get('engine_default', default) != default:
                raise ValueError('標準エンジンが変わりました。一覧を更新してください / Default changed. Refresh the list.')
            for key in ('engine_default', 'engine_folder', '_resolved'):
                v.pop(key, None)
            if action != 'mv_draft':
                v['_resolved'] = tag
            return super().dispatch(action, v)

    def work(self, action, values):
        # Only the single worker binds the model. Busy and pending-save checks
        # prevent another submission from changing the tag while saving/retrying.
        if action == 'generate':
            self.generation_tag = values['_resolved']
            self.engine_manifest, self.engine_template = PROFILES[self.generation_tag]
            self.update(target_engine=self.generation_tag, switch_info=None)
        super().work(action, values)
