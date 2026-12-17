"""Serve the MV project panel using an externally managed local ComfyUI."""
from pathlib import Path
import subprocess
import sys

from local_app import LocalApp, STUDIO_TITLE, folder_path, main, page, runtime
from nvml_probe import nvml_reader
from mv_contract import load_json, validate
from mv_runtime import MVColabApp

runtime.fast_gpu_reader = nvml_reader()


class LocalMVApp(MVColabApp, LocalApp):
    def pick_folder(self, values):
        initial = self.drive_root
        try:
            candidate = folder_path(values.get('folder') or initial)
            if candidate.is_dir():
                initial = candidate
        except (ValueError, OSError):
            pass  # A malformed text entry can still be replaced using the picker.
        title = 'Select a project folder or its parent' if values.get('language') == 'en' else '作品フォルダーまたは親フォルダーを選択'
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).with_name('folder_picker.py')),
                                 str(initial) if initial.is_dir() else '', title],
                                capture_output=True, encoding='utf-8', creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:
            raise RuntimeError('フォルダー選択画面を開けません。パスを入力してください / Enter the folder path manually.')
        return result.stdout.rstrip('\r\n')

    def project(self, folder):
        if (self.drive_root / 'project.json').is_file():
            if folder != self.drive_root.name:
                raise ValueError('作品を選び直してください / Select the current project')
            return self.drive_root, validate(load_json(self.drive_root / 'project.json'), True)
        return super().project(folder)

    def scene(self, folder, cut_id, *, reset_draft=False):
        values = super().scene(folder, cut_id, reset_draft=reset_draft)
        # Two selected local roots can contain identical copies of the same plan.
        values['mv_context']['local_root'] = str(self.drive_root)
        return values

    def dispatch(self, action, values=None):
        values = values or {}
        if action == 'render_preview':
            if not self.ready:
                raise RuntimeError('先に接続してください / Connect first')
            return super().dispatch(action, values)
        if action == 'pick_folder':
            # Waiting for the user must not block status polling or generation.
            return self.pick_folder(values)
        with self.lock:
            if action == 'connect':
                draft = values.get('draft')
                if draft and draft['mv_context'].get('local_root') == str(self.drive_root):
                    super().dispatch('mv_draft', draft)
            if action.startswith('mv_') and not self.ready:
                raise RuntimeError('上部の「接続」を押してください / Connect first')
            if action == 'mv_projects' and (self.drive_root / 'project.json').is_file():
                if self.state['busy'] or self.pending_save:
                    raise RuntimeError('処理・保存の完了を待ってください / Wait for processing and saving')
                _, plan = self.project(self.drive_root.name)
                return [{'folder': self.drive_root.name, 'title': plan['title']}]
            ctx = values.get('mv_context')
            if action in ('preview', 'mv_generate', 'mv_draft') and ctx and ctx.get('local_root') != str(self.drive_root):
                raise ValueError('作業フォルダーが変わりました。カットを再適用してください / Reapply the cut in the current folder')
            # A draft can come from a different ComfyUI installation or Colab.
            # Apply local capabilities to this run only, preserving the draft.
            if action in ('mv_generate', 'generate', 'preview'):
                values = dict(values)
                if 'LTX25ColabAddGuide' not in self.nodes:
                    values['guide_memory'] = False
                if 'LTX25ColabTiledDecode' not in self.nodes:
                    values['tiled'] = False
            return super().dispatch(action, values)


def mv_page(app, token):
    return page(app, token, title=STUDIO_TITLE+' · MV', browse_folder=True,
                folder_label='作品フォルダー（project.json）または親フォルダー / Project folder or parent',
                form_script=(Path(__file__).with_name('local-panel.js')).read_text(encoding='utf-8'))


if __name__ == '__main__':
    main(LocalMVApp, mv_page)
