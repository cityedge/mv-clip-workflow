"""Frozen public assets shared by the two reference trial notebooks."""
import hashlib
from pathlib import Path

MSR_SOURCE = 'liconstudio/ComfyUI-LTX2.5-MSR/03061c18f8a79d26f3c63931dd8e28f5e5d872a6/'
FACE_SOURCE = ('cityedge/mv-still-studio/2ee32fe88aa4a6bcaa4051079bebefac35999b5e/'
               'src/MV_Still_Studio/comfy_nodes/mv_studio_best_face_id/')
DETECTOR_SOURCE = ('vrgamegirl19/VRGDG_CustomNodePack/b00d2f64268a9aba6ec39d1fc4efce302df3b3c8/'
                   'optional_nodes/face_fix/assets/')
MSR_DIR, FACE_DIR = 'mv_reference_msr', 'mv_studio_best_face_id'
NODE_DIR = 'reference_nodes/v1'
LORAS = [
    dict(role='MSR V2', folder='loras', name='LTX-2.5-Licon-MSR-V2.safetensors', bytes=2215094328,
         repo_id='LiconStudio/LTX-2.5-Multiple-Subject-Reference',
         revision='aa19b48f845995525d8ace60cdc89b842e951ce6',
         sha256='7cf982168d4f77f44b02943fb458f937f90c89335dcf7cf71b2f425e78bab713'),
    dict(role='Best Face ID', folder='loras', name='Best_FaceID_v1.0_LoRA.safetensors', bytes=2466643384,
         repo_id='Alissonerdx/LTX-Best-Face-ID', revision='dac8cc2dd6e3cec350810ff1336d04fc120e9561',
         sha256='7aaab2f1bff2af121e0751120ad16a3e443b4223a04b78c51740029d25f17994'),
]


def node(source, folder, name, size, digest):
    return dict(folder=NODE_DIR+'/'+folder, name=name, bytes=size, sha256=digest,
                url='https://raw.githubusercontent.com/'+source+name)


NODES = [
    node(MSR_SOURCE, MSR_DIR, '__init__.py', 132, '4c0f96b0f0006df5a559d09d44b8d521a32d7992383223310b5ba2a3f88e3e42'),
    node(MSR_SOURCE, MSR_DIR, 'nodes.py', 44774, '7565271749e8aedbd7b3cc4840f951f94b60ef893930d9ca12406498d2af6aa0'),
    node(MSR_SOURCE, MSR_DIR, 'LICENSE', 11358, 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'),
    node(FACE_SOURCE, FACE_DIR, '__init__.py', 613, 'e39cd282b46cb3bf9c7d025d5c4a9dabd152d08f3981b604b46fcacbc16138df'),
    node(FACE_SOURCE, FACE_DIR, 'face_crop.py', 1879, '741c9f272db0d4669c8d6404d57dfd301bea0c779e8b7e62a9d7b772b37cb253'),
    node(FACE_SOURCE, FACE_DIR, 'ltx_identity_overlap.py', 48035, '929dcc2434804e8f9c368d219ed891a7229bbfdcf79fa444e1691183b64943fb'),
    node(FACE_SOURCE, FACE_DIR, 'reference_temporal_offset.py', 2492, '0a35dcbbe19c697c47a7669aafccff09e7db183934420499114821992f961297'),
    node(FACE_SOURCE, FACE_DIR, 'LICENSE', 35149, '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986'),
    node(FACE_SOURCE, FACE_DIR, 'NOTICE', 722, 'f8adeadf6ccdac550b09646e6a9b871c5a5fc55eb5ef8bd40ad850d849fe6c97'),
    node(DETECTOR_SOURCE, FACE_DIR+'/assets', 'face_detection_yunet_2023mar.onnx', 232589,
         '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'),
]


def verified_node_files(models):
    # Read only the pinned small files, never import anything directly from the mount.
    files = {}
    for spec in NODES:
        path = Path(models)/spec['folder']/spec['name']
        if not path.is_file() or path.stat().st_size != spec['bytes']:
            raise RuntimeError(f'追加ファイルを確認して06を再実行 / Check file and rerun 06: {path}')
        with path.open('rb') as stream:
            data = stream.read(spec['bytes']+1)
        if hashlib.sha256(data).hexdigest() != spec['sha256']:
            raise RuntimeError(f'不一致ファイルを退避して06を再実行 / Move aside and rerun 06: {path}')
        files[path.relative_to(Path(models)/NODE_DIR)] = data
    return files
