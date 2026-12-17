"""09 child-process extension. No video tensors enter the notebook kernel."""
import re
import subprocess
from pathlib import Path

import folder_paths
import numpy as np
import torch
from comfy.model_management import throw_exception_if_processing_interrupted as check
from .studio_fix import StudioFacePrepare, StudioFaceComposite
from .ltx.looping_sampler import LTXVLoopingSampler


def job_dir(job):
    root = Path(folder_paths.get_input_directory()).resolve()
    path = (root/job).resolve()
    if not re.fullmatch(r'fix_[a-f0-9]{32}', job) or path.parent != root or not path.is_dir():
        raise ValueError('Invalid repair job')
    return path


class ReadClip:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'job': ('STRING',), 'width': ('INT',), 'height': ('INT',), 'count': ('INT',)}}

    RETURN_TYPES = ('IMAGE',)
    FUNCTION = 'read'
    CATEGORY = 'MV09'

    def read(self, job, width, height, count):
        source = job_dir(job)/'source.mp4'
        if not 0 < width*height <= 896*512 or not 0 < count <= 720:
            raise ValueError('Invalid repair dimensions')
        frames = torch.empty((count, height, width, 3), dtype=torch.float32, device='cpu')
        cmd = ['ffmpeg','-nostdin','-v','error','-noautorotate','-i',str(source),
               '-map','0:v:0','-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
            try:
                for dst in frames:
                    check()
                    raw = proc.stdout.read(width*height*3)
                    if len(raw) != width*height*3:
                        raise RuntimeError('Truncated source frame')
                    dst.numpy()[:] = np.frombuffer(raw, np.uint8).reshape(height,width,3)
                    dst.div_(255)
                if proc.stdout.read(1) or proc.wait():
                    raise RuntimeError('Video decode or frame count mismatch')
            finally:
                if proc.poll() is None:
                    proc.kill()
        return (frames,)


class SaveClip:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'images': ('IMAGE',), 'job': ('STRING',), 'repaired': ('INT', {'forceInput': True})}}

    OUTPUT_NODE = True
    RETURN_TYPES = ()
    FUNCTION = 'save'
    CATEGORY = 'MV09'

    def save(self, images, job, repaired):
        if repaired < 1:
            raise ValueError('補修可能な顔がありません / No repairable face')
        folder = job_dir(job)
        count, height, width, _ = images.shape
        cmd = ['ffmpeg','-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24',
               '-s',f'{width}x{height}','-r','24','-i','pipe:0','-i',str(folder/'source.mp4'),
               '-map','0:v:0','-map','1:a:0?','-c:v','libx264','-preset','fast','-crf','19',
               '-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(folder/'fixed.mp4')]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            try:
                for frame in images:
                    check()
                    proc.stdin.write(frame.detach().cpu().mul(255).round_().clamp_(0,255).byte().numpy().tobytes())
                proc.stdin.close()
                if proc.wait():
                    raise RuntimeError('MP4 encode failed')
            finally:
                if proc.poll() is None:
                    proc.kill()
        return {'ui': {'repaired_frames': [int(repaired)], 'frames': [count]}}


NODE_CLASS_MAPPINGS = {
    'MV09Read': ReadClip, 'MV09Save': SaveClip, 'MVStudioFacePrepare': StudioFacePrepare,
    'MVStudioFaceComposite': StudioFaceComposite, 'LTXVLoopingSampler': LTXVLoopingSampler,
}
