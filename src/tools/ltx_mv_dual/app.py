"""One serial MV worker, two local model profiles, no ComfyUI process management."""
import time
from pathlib import Path

from mv_app import LocalMVApp, main, page
from mv_contract import load_json
from dual_engine import DualEngine
from reference import ReferenceMixin

HERE = Path(__file__).resolve().parent
TITLE = 'LTX 2.5 / 2.3 · MV Dual Local'


class DualApp(ReferenceMixin, DualEngine, LocalMVApp):
    previous_engine = None

    @property
    def model_tag(self):
        return self.generation_tag

    def connect(self, values):
        result = super().connect(values)
        if self.previous_engine and self.previous_engine[0] != self.url:
            self.previous_engine = None
            self.update(last_engine=None)
        return result

    def gpu_stats(self):
        stats = self.api('/system_stats')
        device, system = stats['devices'][0], stats['system']
        return dict(used_mib=round((device['vram_total']-device['vram_free']) / 2**20),
                    ram_mib=round((system['ram_total']-system['ram_free']) / 2**20),
                    torch_mib=round((device['torch_vram_total']-device['torch_vram_free']) / 2**20))

    def require_idle(self):
        q = self.api('/queue')
        if q['queue_running'] or q['queue_pending']:
            raise RuntimeError('ComfyUIの処理完了を待ってください / Wait for ComfyUI to become idle')

    def release_previous(self):
        self.update(message='前のモデルを解放中 / Releasing previous model')
        before = self.gpu_stats()
        self.require_idle()
        self.check_cancel()
        started = time.monotonic()
        self.request_backend('/free', {'unload_models': True, 'free_memory': True})
        # /free only queues a request. cudaMallocAsync can report tiny torch
        # allocations with 10 GiB still in use. Check device usage as well.
        quiet = 0
        while True:
            time.sleep(0.5)
            self.check_cancel()
            after = self.gpu_stats()
            elapsed = time.monotonic() - started
            quiet = quiet + 1 if after['torch_mib'] < 1024 and after['used_mib'] < 4096 else 0
            if quiet >= 2:
                break
            if elapsed > 90:
                raise RuntimeError('モデル解放を確認できません。GPU使用量を確認 / Check GPU memory after release: '
                                   + str(after['used_mib']) + ' MiB')
        self.update(switch_info=dict(previous=self.previous_engine[1], target=self.model_tag,
                                     seconds=round(elapsed, 3), before=before, after=after))

    def prepare_generation_backend(self, plan, directory):
        self.check_cancel()
        self.validate_graph(load_json(directory/'workflow.api.json'))
        target = (self.url, self.model_tag)
        if self.previous_engine and self.previous_engine != target:
            self.release_previous()
        self.require_idle()
        self.check_cancel()
        self.previous_engine = target
        return False

    def submit_and_wait(self, graph):
        result = super().submit_and_wait(graph)
        self.update(last_engine=self.model_tag)
        return result


def dual_page(app, token):
    return page(app, token, title=TITLE, browse_folder=True,
                folder_label='作品フォルダー（project.json）または親フォルダー / Project folder or parent',
                form_script='\n'.join((HERE/name).read_text('utf-8') for name in ('local-panel.js','dual.js', 'reference.js', 'local.js')))


if __name__ == '__main__':
    main(DualApp, dual_page, expected_title=TITLE)
