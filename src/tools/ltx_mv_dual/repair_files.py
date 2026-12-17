"""CPU 08 and GPU 09 share one frozen manifest."""
import hashlib
from pathlib import Path

REPAIR_DIR = 'mv_repair_09'
REPAIR_PATH = 'repair_nodes/v1'
QWEN_SOURCE = ('https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/'
               'aacf31a6d48e707f352ecba714cee0680da3479b/')
LTX_SOURCE = ('https://raw.githubusercontent.com/Lightricks/ComfyUI-LTXVideo/'
              'ced6bad92b82f90028e1e1fd5a37527302550fc5/')
DETECTORS = ('https://raw.githubusercontent.com/vrgamegirl19/VRGDG_CustomNodePack/'
             'b00d2f64268a9aba6ec39d1fc4efce302df3b3c8/optional_nodes/face_fix/assets/')


def asset(base, folder, name, size, sha):
    return dict(role='Repair '+name, name=name, folder=folder, bytes=size, sha256=sha, url=base+name)


QWEN = [asset(QWEN_SOURCE+folder+'/', folder, name, size, sha) for folder, name, size, sha in (
    ('diffusion_models', 'qwen_image_2.1_turbo_int8_convrot.safetensors', 7256787829,
     '8144a0182964aa8403ad6dbc011db837304167d235161b9aabaa8532e967314c'),
    ('text_encoders', 'qwen3vl_8b_w4a8.safetensors', 6312105364,
     '7754425e55e7bea2bfde4dde59a4cc236cb44e5ee9c215ea66ef8d47012824eb'),
    ('vae', 'qwen_image_2.1_vae_bf16.safetensors', 675509688,
     'bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9'),
)]
REPAIR_EXTRA = [asset(LTX_SOURCE, REPAIR_PATH+'/ltx', name, size, sha) for name, size, sha in (
    ('looping_sampler.py',39117,'27c9c7cb5caabc6d508cbca3d6ca02dd51e122a7066132fc4f9063506a3b2a3a'),
    ('easy_samplers.py',38358,'a513ff79d34af26bc3c32ddc89e4436d17e2f2969bdc3e6dae58d875d74dbcd1'),
    ('guide.py',4532,'e373d7a7f0d841061765633729e750bfaef03ad1b68d683cb48d54528f0838c1'),
    ('latent_norm.py',2415,'bfcd7ed88567c59db4476710e50463a55e0b9ce6fd881aa3680cabf80573e7fc'),
    ('iclora_attention.py',2715,'830248fb9e978bdcf61c4fc37f1ce4bf71ec37df40623890e7329594e096c0c9'),
    ('latents.py',24081,'09c52b496ac183527682c77fd038eccbaca6894c75a33ea0c4bb0fdc2073bc16'),
    ('nodes_registry.py',5644,'2e7d02a6d94faceb4e2d8fed0e0b9a7085dccec84d1c1e90ba4383705bf57982'),
    ('LICENSE',21467,'7c8ef302fa1444a3a5650c2dfa09c6927a52b233202431023abb32519f354397'),
)] + [
    asset(DETECTORS, REPAIR_PATH+'/assets', 'opencv_face_deploy.prototxt', 28104,
          'dcd661dc48fc9de0a341db1f666a2164ea63a67265c7f779bc12d6b3f2fa67e9'),
    asset(DETECTORS, REPAIR_PATH+'/assets', 'opencv_face_res10_fp16.caffemodel', 5351047,
          '510ffd2471bd81e3fcc88a5beb4eae4fb445ccf8333ebc54e7302b83f4158a76'),
]


def install_repair(app):
    import shutil
    if not all(shutil.which(cmd) for cmd in ('ffmpeg', 'ffprobe')):
        raise RuntimeError('FFmpeg / ffprobe required')
    dest = app.comfy / 'custom_nodes' / REPAIR_DIR
    for item in REPAIR_EXTRA:
        src = app.models/item['folder']/item['name']
        if not src.is_file() or src.stat().st_size != item['bytes']:
            raise RuntimeError('08を再実行してください / Rerun 08: '+str(src))
        data = src.read_bytes()
        if hashlib.sha256(data).hexdigest() != item['sha256']:
            raise RuntimeError('08のファイル不一致 / Repair hash mismatch: '+str(src))
        target = dest / src.relative_to(app.models/REPAIR_PATH)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (dest/'ltx/__init__.py').write_text('', encoding='utf-8')
    for src, name in [('repair_io.py','__init__.py'), ('studio_fix.py','studio_fix.py'),
                      ('STUDIO_FACE_LICENSE','LICENSE')]:
        shutil.copyfile(Path(__file__).parent/src, dest/name)


def check_repair(info):
    required = {'MV09Read', 'MV09Save', 'MVStudioFacePrepare', 'MVStudioFaceComposite',
                'LTXVLoopingSampler', 'TextEncodeQwenImage21', 'QwenImage21Cache',
                'SamplerCustom', 'ManualSigmas', 'RebatchImages', 'SaveImage', 'ImageBatch'}
    if required - info.keys():
        raise RuntimeError('顔補修ノード不足 / Missing repair nodes: '+str(sorted(required-info.keys())))
