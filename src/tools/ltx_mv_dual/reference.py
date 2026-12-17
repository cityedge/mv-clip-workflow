"""Local and Colab trials. Decorate only active passes, after #05 constructs its input guides."""
from pathlib import Path
import hashlib
import re
import sys

from mv_contract import inside, leaf

HERE = Path(__file__).resolve().parent
MSR = 'LTX-2.5-Licon-MSR-V2.safetensors'
FACE = 'Best_FaceID_v1.0_LoRA.safetensors'
YUNET = 'face_detection_yunet_2023mar.onnx'
LIMITS = {'msr1': (.4, 0, 1), 'msr2': (.6, 0, 1), 'lora': (.8, 0, 2), 'guidance': (1., 1, 10)}


def settings(raw=None):
    raw = {} if raw is None else raw
    if not isinstance(raw, dict) or type(raw.get('enabled', False)) is not bool:
        raise ValueError('人物参照の設定を確認 / Invalid reference setting')
    name = raw.get('name', '')
    if name != '' and (not leaf(name) or not re.search(r'\.(png|jpe?g|webp)$', name, re.I)):
        raise ValueError('参照画像のファイル名を確認 / Invalid reference filename')
    values = dict(enabled=raw.get('enabled', False), name=name)
    for key, (default, low, high) in LIMITS.items():
        value = raw.get(key, default)
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError('人物参照の強度を確認 / Invalid reference strength: ' + key)
        values[key] = value
    return values


def images(root):
    folder = inside(root, 'references')
    if not folder.is_dir():
        return []
    return sorted((p.name for p in folder.iterdir() if leaf(p.name)
                   and p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp')
                   and not p.is_symlink() and p.is_file() and p.resolve().parent == folder),
                  key=str.casefold)


def face_crop(image, width, height):
    # For installations with the original BFS node and no Studio crop node.
    model = HERE / YUNET
    if not model.is_file() or hashlib.sha256(model.read_bytes()).hexdigest() != (
            '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'):
        raise ValueError('顔検出モデルを確認 / Check YuNet: ' + YUNET)
    extra = str(HERE / 'optional')
    if extra not in sys.path:
        sys.path.append(extra)
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ValueError('顔検出にOpenCVが必要です / Install opencv-python-headless') from exc
    w, h = image.size
    scale = min(960 / h, 1920 / w)
    size = max(1, round(w * scale)), max(1, round(h * scale))
    detector = cv2.FaceDetectorYN.create(str(model), '', size, .8, .3)
    faces = detector.detect(cv2.resize(cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR), size))[1]
    if faces is None or not len(faces):
        raise ValueError('顔を検出できません。正面の顔写真を選択 / No face detected. Select a front portrait.')
    x, y, fw, fh = max(faces, key=lambda f: f[2]*f[3])[:4]
    cw, ch = min(w, max(1, round(h * width / height))), min(h, max(1, round(w * height / width)))
    left = min(w-cw, max(0, round((x + fw/2)*w/size[0] - cw/2)))
    top = min(h-ch, max(0, round((y + fh/2)*h/size[1] - ch/2)))
    return image.crop((left, top, left+cw, top+ch))


def attach(graph, tag, opt, plan, directory, source, nodes):
    from PIL import Image, ImageOps
    msr = tag == 'LTX25'
    studio = 'MVStudioBestFaceID' in nodes
    crop_node = 'MVStudioFaceIDCrop' in nodes
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert('RGB')
        if not msr and not crop_node:
            image = face_crop(image, plan['width'], plan['height'])
        image.save(directory/'reference.png')
    plan['reference'] = dict(opt, technique='MSR V2' if msr else 'Best Face ID',
                             sha256=hashlib.sha256((directory/'reference.png').read_bytes()).hexdigest())
    graph['ref:image'] = dict(class_type='LoadImage', inputs=dict(image=directory.name+'/reference.png'))
    ref = ['ref:image', 0]
    if not msr and crop_node:
        graph['ref:crop'] = dict(class_type='MVStudioFaceIDCrop', inputs=dict(
            image=ref, width=plan['width'], height=plan['height']))
        ref = ['ref:crop', 0]
    graph['ref:loader'] = dict(
        class_type='ComfyUILTX25MSRICLoRALoader' if msr else 'LoraLoaderModelOnly',
        inputs=dict(model=['271:215', 0], lora_name=MSR if msr else FACE,
                    strength_model=1.0 if msr else opt['lora']))
    if msr and not re.search(r'\bpic1\b', graph['231']['inputs']['text'], re.I):
        graph['231']['inputs']['text'] += ' The main person is the person in pic1.'
    for i, guider, concat in ((1, '218:185', '218:199'), (2, '219:188', '219:190')):
        if guider not in graph:
            continue  # Full 8 has no refinement pass.
        g = graph[guider]['inputs']
        av = graph[concat]['inputs']
        key = 'ref:guide'+str(i)
        params = dict(positive=g['positive'], negative=g['negative'], latent=av['video_latent'], vae=['271:256', 0])
        if msr:
            # Keep first/last frame guides. Never feed cleared attention from CropGuides into MSR.
            if params['positive'][0] == '219:903':
                params.update(positive=['181', 0], negative=['181', 1])
            params.update(pic1=ref, msr_parameters=['ref:loader', 1], strength=opt['msr'+str(i)],
                          reference_frames='33', use_tiled_encode=False, tile_size=256, tile_overlap=64)
            graph[key] = dict(class_type='ComfyUILTX25MSRMultiReferenceGuide', inputs=params)
            g.update(model=['ref:loader', 0], positive=[key, 0], negative=[key, 1])
            av['video_latent'] = [key, 2]
            crop = '219:903' if i == 1 else 'flf:crop2'
            graph[crop] = dict(class_type='LTXVCropGuides', inputs=dict(
                positive=[key, 0], negative=[key, 1], latent=['219:220' if i == 1 else '236:223', 0]))
            consumer = graph['219:192' if i == 1 and '219:188' in graph else '936']
            consumer['inputs']['samples'] = [crop, 2]
        else:
            params.update(model=['ref:loader', 0], reference_image=ref, source_id=2., phase_scale=1.,
                          ref_resize_mode='match_target', debug_log=False, crop_anchor='center', layout='overlap',
                          reference_temporal_offset_latents=0, reference_guidance_scale=opt['guidance'])
            graph[key] = dict(class_type='MVStudioBestFaceID' if studio else 'LTXIdentityOverlapConditioning',
                              inputs=params)
            g.update(model=[key, 0], positive=[key, 1], negative=[key, 2])
            av['video_latent'] = [key, 3]


class ReferenceMixin:
    def scene(self, folder, cut_id, *, reset_draft=False):
        v = super().scene(folder, cut_id, reset_draft=reset_draft)
        v['reference'] = settings(v.get('reference'))
        v['reference_files'] = images(self.project(folder)[0])
        return v

    def dispatch(self, action, values=None):
        if action == 'mv_cuts':
            with self.lock:
                result = super().dispatch(action, values)
                return dict(result, reference_files=images(self.project(values['folder'])[0]))
        if action in ('generate', 'mv_generate', 'mv_draft'):
            with self.lock:
                values = dict(values or {})
                values.pop('reference_files', None)
                values.pop('_reference_folder', None)
                values['reference'] = opt = settings(values.get('reference'))
                if action != 'mv_draft' and opt['enabled']:
                    folder = (values.get('mv_context') or {}).get('folder') or values.get('engine_folder')
                    if not folder or opt['name'] not in images(self.project(folder)[0]):
                        raise ValueError('作品の references に画像を置き再選択 / Select an image from project references')
                    values['_reference_folder'] = folder
                return super().dispatch(action, values)
        return super().dispatch(action, values)

    def apply_reference(self, graph, plan, values, directory):
        opt = values['reference']
        if opt['enabled']:
            root = self.project(values['_reference_folder'])[0]
            source = inside(inside(root, 'references'), opt['name'])
            attach(graph, self.generation_tag, opt, plan, directory, source, self.nodes)
            if self.mv_active:
                self.mv_active['reference'] = plan['reference']
