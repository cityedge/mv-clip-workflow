"""Isolated GPU worker for the two upscale engines."""
import contextlib
import json
from pathlib import Path
import sys
import time

from upscale_profiles import LIVE_OUTPUTS, OUTPUTS


def emit(**fields):
    print(json.dumps(fields), flush=True)


def run():
    drive, cache, tmp = map(Path, sys.argv[1:4])
    quality = sys.argv[4]
    if quality not in OUTPUTS:
        raise ValueError('Invalid output')
    mode = quality+'_x4'
    if sys.platform == 'win32':
        trial = Path(sys.prefix).parent/'output/ltx-mv-dual/upsample-trial'
        if (trial/'runtime').is_dir():
            sys.path.insert(0, str(trial/'runtime'))
        if (trial/'models').is_dir():
            cache = trial/'models'
    with contextlib.redirect_stdout(sys.stderr):
        import efrlfn
        if not efrlfn.torch.cuda.is_available():
            raise RuntimeError('CUDA GPU が必要です / CUDA GPU required')
        if quality in LIVE_OUTPUTS:
            from liveaction import LiveAction
            model = LiveAction(cache)
            mode = 'FHD_x2' if quality == 'FHD2' else '720P_x2'
            efrlfn.MODES['720P_x2'] = (2, 1280, 720)
        else:
            efrlfn.prepare_weights(drive, cache, 4)
            model = efrlfn.Scaler('efrlfn4', cache)
    for command in sys.stdin:
        if command.strip() != 'run' or (tmp/'stop').exists():
            return
        source = tmp/'source.mp4'
        info = efrlfn.probe(source)
        rect = efrlfn.framing(mode, info['width'], info['height'])
        scale = efrlfn.resize_output(model, mode, rect)
        start = time.monotonic()
        last = 0

        def progress(frame, total):
            nonlocal last
            now = time.monotonic()
            if (tmp/'stop').exists():
                raise InterruptedError()
            if frame == total or now-last >= .5:
                emit(frame=frame, total=total, fps=round(frame/(now-start), 1))
                last = now

        stats = efrlfn.process(source, tmp/'output.mp4', info, scale, info['frames'], progress, rect[-2:])
        emit(**stats['output'])


if __name__ == '__main__':
    try:
        run()
    except Exception as exc:
        emit(error=str(exc) or type(exc).__name__)
        raise
