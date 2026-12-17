"""Setup hooks for the optional two-engine person reference trial."""
import subprocess

from reference_files import MSR_DIR, FACE_DIR, LORAS, verified_node_files


def install_reference_nodes(app):
    files = verified_node_files(app.models)
    destination = app.comfy / 'custom_nodes'
    for relative, data in files.items():
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    # The detector runs in the ComfyUI child. Leave the notebook's NumPy and Torch alone.
    python = app.venv/'bin/python'
    probe = [str(python), '-c', 'import cv2; assert hasattr(cv2, "FaceDetectorYN")']
    if subprocess.run(probe, capture_output=True).returncode:
        app.command([python, '-m', 'pip', 'install', '--disable-pip-version-check', '-q', '--no-deps',
                     'opencv-python-headless==4.11.0.86'], '顔検出を準備 / Installing OpenCV')
        app.command(probe, '顔検出ライブラリを確認 / Checking OpenCV')
    print('人物参照ノードと顔検出器を照合しました / Reference nodes and detector verified.', flush=True)


def check_reference_nodes(info):
    required = {'ComfyUILTX25MSRICLoRALoader', 'ComfyUILTX25MSRMultiReferenceGuide',
                'MVStudioFaceIDCrop', 'MVStudioBestFaceID', 'LoraLoaderModelOnly'}
    missing = required - info.keys()
    if missing:
        raise RuntimeError('人物参照ノードの起動に失敗 / Reference nodes failed to load: '+', '.join(sorted(missing)))
    for key, spec in zip(('ComfyUILTX25MSRICLoRALoader', 'LoraLoaderModelOnly'), LORAS):
        combo = info[key]['input']['required']['lora_name']
        options = combo[0] if isinstance(combo[0], list) else combo[1].get('options', [])
        if spec['name'] not in options:
            raise RuntimeError('06の保存先とモデルを確認 / Check the LoRA from 06: '+spec['name'])
    return frozenset(required)
