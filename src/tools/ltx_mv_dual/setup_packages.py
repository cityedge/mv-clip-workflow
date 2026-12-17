"""Explicit add-only setup for the Python selected by the Windows launcher."""
import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PYTHON = [sys.executable, '-X', 'utf8', '-B']
PIP = [*PYTHON, '-m', 'pip', '--disable-pip-version-check', '--no-input', 'install']
WORKERS = {
    'vocals': ('demucs_packages', ['torch', 'torchaudio'], ['numpy', 'julius', 'demucs==4.0.1']),
    'upscale': ('upscale_packages', ['torch'], ['numpy']),
}


def specs(mode):
    packages = ['-r', str(HERE/'requirements.txt')]
    if mode == 'basic':
        return packages
    path = HERE/'local-paths.json'
    paths = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    for feature, (key, prerequisites, extra) in WORKERS.items():
        if mode not in ('all', feature):
            continue
        if paths.get(key):
            print(f'{key} 指定済み。別環境は対象外です / External package path, skipping {feature}.')
            continue
        for name in prerequisites:
            try:
                metadata.version(name)
            except metadata.PackageNotFoundError:
                raise ValueError(f'{name} を先に用意してください / Install compatible {name} first. '
                                 'README_JA_EN.md (1)') from None
        packages.extend(p for p in extra if p not in packages)
    return packages


def key(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def additions(plan):
    # Inspect transitive dependencies too. A resolver may choose to downgrade
    # an existing CUDA package even if it was never requested explicitly.
    present = {key(d.name) for d in metadata.distributions() if d.name}
    result = []
    for item in plan['install']:
        name, version = (item['metadata'][k] for k in ('name', 'version'))
        if key(name) in present or key(name) in ('torch', 'torchaudio', 'torchvision'):
            raise ValueError(f'{name}=={version} への変更が必要です。追加を中止しました。'
                             ' / Would change an existing or PyTorch package. No installation. '
                             'README_JA_EN.md (1)')
        result.append(f'{name}=={version}')
    return result


def setup(mode):
    print('対象のPython / Target Python:', sys.executable, flush=True)
    if any(os.environ.get(k) for k in ('PIP_TARGET','PIP_PREFIX','PIP_ROOT','PIP_USER','PIP_IGNORE_INSTALLED')):
        raise ValueError('pip のインストール先設定を確認 / Check pip environment overrides.')
    requirements = specs(mode)
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder)/'plan.json'
        subprocess.run([*PIP, '--dry-run', '--report', str(report), *requirements], check=True)
        pending = additions(json.loads(report.read_text(encoding='utf-8')))
    if not pending:
        print('追加は不要です / No packages to add.')
    else:
        print('追加予定 / Packages to add:', ', '.join(pending))
        if input('追加しますか？ / Install? [y/N] ').strip().lower() not in ('y','yes'):
            print('中止しました / Cancelled.')
            return
        # Only request the reviewed versions, without a second dependency resolution.
        subprocess.run([*PIP, '--no-deps', *pending], check=True)
    subprocess.run([*PYTHON, '-c', 'from PIL import Image; from websocket import create_connection'], check=True)
    print('Generatorを再起動して「環境チェック」を実行 / Restart Generator and run Check setup.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup', nargs='?', choices=['basic', *WORKERS, 'all'], const='basic', required=True)
    try:
        setup(parser.parse_args().setup)
    except (OSError, EOFError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'{exc}\n導入手順 / Setup: README_JA_EN.md (1)')
