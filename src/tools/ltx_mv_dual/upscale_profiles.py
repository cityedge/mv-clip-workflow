"""Shared upscale output IDs and pinned LiveActionSR Quality weights."""
import hashlib

LIVE_NAME = 'quality.safetensors'
LIVE_SIZE = 192032
LIVE_HASH = '9a6c7aa7fccb67ee4d3e93a2f5c92eda83c0a0da7a06f12af1d489df8973e0ab'
LIVE_REVISION = '323758788f666034f36e1d7e6628db7816e31ef3'
LIVE_URL = f'https://huggingface.co/PianoNic/LiveActionSR-2x/resolve/{LIVE_REVISION}/{LIVE_NAME}'
LIVE_OUTPUTS = ('FHD2', '720P')
OUTPUTS = LIVE_OUTPUTS + ('FHD', 'WQHD')


def live_weights(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(LIVE_SIZE + 1)
        if len(raw) == LIVE_SIZE and hashlib.sha256(raw).hexdigest() == LIVE_HASH:
            return raw
    except OSError:
        pass
    return None


def output_label(quality):
    if quality in LIVE_OUTPUTS:
        return 'LiveActionSR · ' + ('FHD' if quality == 'FHD2' else '720p')
    return 'EfRLFN · ' + quality
