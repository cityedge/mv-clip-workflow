"""Build the skills-only MV Clip Workflow plugin from canonical skill sources."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

import yaml


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = 'mv-clip-workflow'
SKILLS = {
    'plan-colab-mv': [
        'SKILL.md', 'LICENSE', 'agents/openai.yaml',
        'references/colab-handoff.md', 'references/output-format.md',
        'references/prompt-writing.md', 'references/reference-preparation.md',
        'references/video-plan.md', 'references/video-plan.schema.json',
        'references/video-plan.example.json', 'references/video-plan.reference.example.json',
        'scripts/validate_video_plan.py', 'scripts/suggest_cuts.py',
    ],
    'generate-mv-images': [
        'SKILL.md', 'LICENSE', 'agents/openai.yaml',
        'references/plan-input.md', 'references/image-execution.md',
        'references/state-and-delivery.md',
        'scripts/checkpoint.py',
    ],
    'make-jizura-srt': [
        'SKILL.md', 'LICENSE', 'agents/openai.yaml', 'scripts/jizura.py',
    ],
}


def utf8(path):
    raw = path.read_bytes()
    if path.is_symlink() or raw.startswith(b'\xef\xbb\xbf'):
        raise ValueError(f'Expected regular UTF-8 text without BOM: {path}')
    return raw.decode('utf-8').replace('\r\n', '\n').encode('utf-8')


def collect(plugin=PLUGIN, skills=SKILLS):
    release = ROOT / 'release' / plugin
    contents = {name: utf8(release / name) for name in ['plugin.json', 'assets/icon.svg']}
    manifest = json.loads(contents['plugin.json'])
    assert manifest['$schema'] == 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
    assert manifest['name'] == plugin
    assert re.fullmatch(r'\d+\.\d+\.\d+(?:-alpha\.\d+)?', manifest['version'])
    assert not {'skills', 'mcpServers', 'apps', 'interface'} & manifest.keys()
    ui = manifest['extensions']['com.openai']['interface']
    assert 0 < len(ui['displayName']) <= 30
    assert 0 < len(ui['shortDescription']) <= 30
    assert ui['category'] == 'Creativity'
    assert isinstance(ui['capabilities'], list)
    prompts = ui['defaultPrompt']
    assert isinstance(prompts, list) and 1 <= len(prompts) <= 3
    assert all(isinstance(p, str) and 0 < len(p) <= 128 and '\n' not in p for p in prompts)
    assert len(set(prompts)) == len(prompts)
    for field in ['logo', 'composerIcon']:
        assert ui[field] == './assets/icon.svg'
    icon = ET.fromstring(contents['assets/icon.svg'])
    assert icon.tag == '{http://www.w3.org/2000/svg}svg'
    assert icon.get('width') == icon.get('height') == '256'
    assert len(contents['assets/icon.svg']) < 5 * 1024 * 1024
    links = 0
    for name, files in skills.items():
        source = ROOT / '.agents/skills' / name
        actual = {p.relative_to(source).as_posix() for p in source.rglob('*')
                  if p.is_file() and '__pycache__' not in p.relative_to(source).parts}
        assert actual == set(files), (name, actual ^ set(files))
        for relative in files:
            path = source / relative
            data = utf8(path)
            contents[f'skills/{name}/{relative}'] = data
            if path.suffix == '.md':
                body = data.decode('utf-8')
                assert sum(line.startswith('```') for line in body.splitlines()) % 2 == 0
                for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)', body):
                    if link.startswith(('https://', '#')):
                        continue
                    target = (path.parent / link.split('#')[0]).resolve()
                    assert target.is_relative_to(source.resolve()) and target.is_file(), (name, link)
                    links += 1
        text = contents[f'skills/{name}/SKILL.md'].decode('utf-8')
        front = yaml.safe_load(text.split('---', 2)[1])
        assert text.startswith('---\n') and front['name'] == name and front['description'].strip()
        agent = yaml.safe_load(contents[f'skills/{name}/agents/openai.yaml'])
        assert agent['interface']['display_name'].strip()
        assert 25 <= len(agent['interface']['short_description']) <= 64
        assert f'${name}' in agent['interface']['default_prompt']
        assert agent.get('policy', {}).get('allow_implicit_invocation', True) is True
    license_data = contents[f'skills/{next(iter(skills))}/LICENSE']
    assert all(contents[f'skills/{skill}/LICENSE'] == license_data for skill in skills)
    contents['LICENSE'] = license_data
    return manifest, contents, links


def package(output, plugin=PLUGIN, skills=SKILLS):
    output = output.resolve()
    if output.is_relative_to(ROOT.resolve()):
        raise ValueError('Use the workspace output/ directory outside MV_Studio_Next for releases')
    manifest, contents, links = collect(plugin, skills)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'x') as archive:
        for relative, data in sorted(contents.items()):
            entry = zipfile.ZipInfo(f'{plugin}/{relative}')
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        expected = {f'{plugin}/{key}': data for key, data in contents.items()}
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(expected)
        assert all(archive.read(key) == data for key, data in expected.items())
    return dict(path=str(output), name=plugin, version=manifest['version'], skills=list(skills),
                files=len(contents), local_links=links, bytes=output.stat().st_size,
                sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                utf8_no_bom=True, zip_matches_source=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New ZIP path; never overwrite an existing release')
    args = parser.parse_args()
    try:
        print(json.dumps(package(args.output), ensure_ascii=False, indent=2))
    except (OSError, ValueError, AssertionError, zipfile.BadZipFile) as exc:
        parser.exit(1, f'Package validation failed: {exc}\n')


if __name__ == '__main__':
    main()
