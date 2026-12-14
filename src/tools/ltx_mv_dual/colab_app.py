"""Colab #05. One private ComfyUI process, both model sets on disk."""
import time

from dual_engine import DualEngine, PROFILES
from ltx25_runtime import log_tail
from mv_runtime import MVColabApp


def combined_manifest():
    files = []
    seen = set()
    for tag, (manifest, _) in PROFILES.items():
        for spec in manifest['files']:
            key = (spec['folder'], spec['name'])
            if key in seen:
                raise ValueError('Duplicate model path: ' + '/'.join(key))
            seen.add(key)
            files.append(dict(spec, role=tag + ' ' + spec['role']))
    return {'files': files}


class DualColabApp(DualEngine, MVColabApp):
    # Fixed identity for setup/form guards. generation_tag belongs to the worker.
    model_tag = 'DUAL'
    previous_engine = None

    def prepare_generation_backend(self, plan, directory):
        previous = self.previous_engine
        if not self.backend_used or previous == self.generation_tag:
            return super().prepare_generation_backend(plan, directory)

        # A switch also satisfies the >12 s rule. Restart only the child process.
        self.check_cancel()
        label = f'{previous} → {self.generation_tag}'
        self.update(phase='restarting', message=f'{label} · エンジン切り替え中 / Switching engine')
        self.record_phase('restarting')
        (directory/'backend-before-restart.log').write_text(log_tail(self.log, 60000), encoding='utf-8')
        start = time.monotonic()
        self.restart_backend()
        self.update(switch_info=dict(previous=previous, target=self.generation_tag,
                                     seconds=round(time.monotonic()-start, 3)))
        return True

    def submit_and_wait(self, graph):
        # Even failed inference can leave this profile's weights in memory.
        self.previous_engine = self.generation_tag
        result = super().submit_and_wait(graph)
        self.update(last_engine=self.generation_tag)
        return result
