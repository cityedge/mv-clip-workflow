"""Per-prompt progress for the two graphs used by the 09 repair worker."""
import re
from pathlib import Path


def motion_chunks(graph):
    # Mirror StudioFacePrepare's guarded 8n+1 frames and the pinned
    # LTXVLoopingSampler's end-index range in latent time (8 frames per unit).
    track = graph['5370']['inputs']
    sampler = graph['4880']['inputs']
    count = graph['5309']['inputs']['count']
    padded = count + track.get('warm_up_frames', 8) + max(8, track.get('cool_down_frames', 8))
    frames = (padded-1+7)//8 + 1
    tile = sampler['temporal_tile_size']//8
    stride = tile - sampler['temporal_overlap']//8
    if stride <= 0:
        return None
    return len(range(tile, frames+stride, stride)) * sampler['horizontal_tiles'] * sampler['vertical_tiles']


class RepairProgress:
    labels = {
        '5309':'動画を読込 / Reading clip', '5370':'顔追跡 / Tracking',
        'split':'代表画像を準備 / Preparing faces',
        '11':'代表画像の解析 / Encoding faces', 'original':'元画像を変換 / Encoding originals',
        '12':'Qwen · 代表画像 / Face', '13':'画像を復号 / Decoding faces',
        'anchors':'代表画像を保存 / Saving faces', '5290':'映像を変換 / Encoding video',
        '2483':'テキスト処理 / Encoding text', '4880':'LTX · 復元区間 / Segment',
        '5289':'映像を復号 / Decoding video', '5330':'顔を合成 / Compositing',
        '5331':'補修動画を書き出し / Encoding repair',
    }

    def __init__(self, graph, log):
        self.node = None
        self.index = 1
        self.previous = 0
        self.log = Path(log)
        try:
            self.offset = self.log.stat().st_size
        except OSError:
            self.offset = 0
        self.motion = '4880' in graph
        self.total = motion_chunks(graph) if self.motion else None
        self.steps = (len(graph['4896']['inputs']['sigmas'].split(','))-1 if self.motion else
                      len(graph['schedule']['inputs']['sigmas'].split(','))-1
                      - graph.get('tail',{}).get('inputs',{}).get('step',0))

    def read_count(self):
        # Detection may skip or duplicate anchors. Use its flushed count, never
        # infer it from the interval. Ignore output from earlier prompts.
        try:
            with self.log.open('rb') as src:
                src.seek(0,2)
                src.seek(max(self.offset,src.tell()-65536))
                matches = re.findall(rb'(\d+) anchor\(s\) from source indices',src.read(65536))
            if matches and len(matches[-1]) <= 4:
                self.total = int(matches[-1])
        except OSError:
            pass

    def event(self, kind, data):
        if kind == 'executing':
            self.node = str(data.get('node'))
        elif kind != 'progress':
            return None
        node = str(data.get('node') or self.node)
        label = self.labels.get(node)
        if not label:
            return None
        if kind == 'executing' and not self.motion and self.total is None and node in ('split','11','original','12'):
            self.read_count()
        if node not in ('12','4880'):
            if kind == 'progress':
                label += f" · {data.get('value',0)}/{data.get('max','?')}"
            return label
        if kind == 'progress':
            value = data.get('value')
            if data.get('max') != self.steps or not isinstance(value,int) or not 1 <= value <= self.steps:
                return None
            # One sampling run per representative image or temporal segment.
            # Ignore duplicate updates and other progress bars inside the node.
            if value == 1 and self.previous == self.steps:
                self.index += 1
                if self.total and self.index > self.total:
                    self.total = None
            self.previous = value
        total = self.total if self.total and self.index <= self.total else '?'
        step = f' · {self.previous}/{self.steps}' if self.previous else ''
        return f'{label} {self.index}/{total}{step}'
