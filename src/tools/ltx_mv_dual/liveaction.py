"""PianoNic LiveActionSR-2x Quality, BT.709 luma with bilinear chroma."""
import json

import torch
import torch.nn.functional as F

from efrlfn import Scaler
from upscale_profiles import LIVE_NAME, live_weights


class LiveAction(Scaler):
    scale = 2

    def __init__(self, folder):
        raw = live_weights(folder / LIVE_NAME)
        if raw is None:
            raise ValueError('LiveActionSR Quality のファイルを確認 / Check LiveActionSR Quality: ' + LIVE_NAME)
        # This pinned checkpoint contains only F32 weights. Read its verified
        # buffers directly so existing torch + numpy installations still work.
        start = 8 + int.from_bytes(raw[:8], 'little')
        headers = json.loads(raw[8:start])
        data = bytearray(raw[start:])

        def tensor(key):
            spec = headers[key]
            offset, end = spec['data_offsets']
            return torch.frombuffer(data, dtype=torch.float32, count=(end-offset)//4,
                                    offset=offset).reshape(spec['shape'])

        self.layers = []
        for i in range(7):
            prefix = f'convs.{i}.conv.'
            w = tensor(prefix+'weight').contiguous(memory_format=torch.channels_last)
            self.layers.append((w.cuda().half(), tensor(prefix+'bias').cuda().half()))

    def infer(self, rgb):
        x = rgb.float()
        y = .2126*x[:, :1] + .7152*x[:, 1:2] + .0722*x[:, 2:]
        z = y.half()
        for i, (kernel, bias) in enumerate(self.layers):
            z = F.conv2d(F.pad(z, (1, 1, 1, 1), mode='replicate'), kernel, bias)
            if i < 6:
                z.relu_()
        residual = F.pixel_shuffle(z, 2).float()
        base = F.interpolate(y, scale_factor=2, mode='bilinear', align_corners=False)
        delta = (base + residual).clamp_(0, 1) - base
        x = F.interpolate(x, scale_factor=2, mode='bilinear', align_corners=False)
        return x.add_(delta).clamp_(0, 1)
