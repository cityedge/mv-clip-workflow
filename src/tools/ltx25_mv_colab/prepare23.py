"""Public, revision-pinned LTX-2.3 downloads for the CPU notebook."""
import hashlib
import shutil
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path


def check_23(manifest, drive_root):
    root = Path(drive_root) / 'models'
    ok = True
    for spec in manifest['files']:
        target = root / spec['folder'] / spec['name']
        valid = target.is_file() and target.stat().st_size == spec['bytes']
        ok &= valid
        print('OK' if valid else 'CHECK', target)
    if not ok:
        print('不足・サイズ不一致は③を再実行してください / Rerun ③ for missing or wrong-sized files.')
    return ok


def fetch_23(spec, path):
    url = f"https://huggingface.co/{spec['repo_id']}/resolve/{spec['revision']}/{spec['path']}?download=true"
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(url, timeout=120) as response, path.open('wb') as out:
        while block := response.read(4 * 1024 * 1024):
            out.write(block)
            digest.update(block)
            size += len(block)
            if size % (1024 ** 3) == 0:
                print(f"  {size / 1e9:.1f} / {spec['bytes'] / 1e9:.1f} GB", flush=True)
    if size != spec['bytes'] or digest.hexdigest() != spec['sha256']:
        raise OSError('サイズまたはSHA-256不一致 / Size or SHA-256 mismatch: ' + spec['name'])


def download_23(manifest, drive_root):
    root = Path(drive_root) / 'models'
    for i, spec in enumerate(manifest['files'], 1):
        target = root / spec['folder'] / spec['name']
        print(f"[{i}/{len(manifest['files'])}] {target.name}", flush=True)
        if target.is_file():
            if target.stat().st_size != spec['bytes']:
                raise RuntimeError(f'サイズ不一致。既存ファイルを退避して③を再実行 / Move the wrong-sized file aside and rerun ③: {target}')
            print('配置済み / Already present')
            continue
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / 'model'
            if shutil.disk_usage(tmp).free < spec['bytes']:
                raise RuntimeError('一時ディスクの空き不足 / Insufficient local disk space')
            for attempt in range(3):
                try:
                    fetch_23(spec, local)
                    break
                except OSError:
                    if attempt == 2:
                        raise
                    print('再試行 / Retrying…', flush=True)
                    time.sleep(3)
            print('検証済み。Driveに保存中 / Verified. Saving to Drive…', flush=True)
            part = target.with_name(target.name + '.' + uuid.uuid4().hex + '.partial')
            try:
                shutil.copyfile(local, part)
                if part.stat().st_size != spec['bytes'] or target.exists():
                    raise OSError('Driveへの保存を確認できません / Check Drive destination: ' + str(target))
                part.replace(target)
            finally:
                part.unlink(missing_ok=True)
    print('④で保存を確定してください / Run ④ to finish saving.')
