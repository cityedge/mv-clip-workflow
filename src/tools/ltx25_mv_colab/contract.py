"""Dependency-free MV validation. Only readers with per-cut portrait support opt into v2."""
import json
import math
import re
from pathlib import Path

LIMIT = 2 * 1024 * 1024
PERSON_REFERENCES = False


def load_json(path):
    with Path(path).open('rb') as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError('JSON exceeds 2 MiB')
    return json.loads(data)


def leaf(value):
    return (isinstance(value, str) and 0 < len(value) <= 180
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]', value)
            and not re.search(r'[. ]$', value)
            and not re.match(r'^(\.|\.\.|con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)', value, re.I))


def validate(p, project=False):
    def require(ok, field):
        if not ok:
            raise ValueError('JSON: ' + field)
    def ident(s):
        return isinstance(s, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', s)
    def num(n):
        return type(n) in (int, float) and math.isfinite(n)
    def string(s):
        return isinstance(s, str) and bool(s.strip())
    require(isinstance(p, dict), 'object')
    v2 = PERSON_REFERENCES and p.get('format') == ('mv-colab-project/2' if project else 'mv-video-plan/2')
    require(v2 or p.get('format') == ('mv-colab-project/1' if project else 'mv-video-plan/1'), 'format')
    require(ident(p.get('project_id')) and string(p.get('title')) and len(p['title']) <= 180, 'project_id / title')
    require(p.get('shape') in ('landscape', 'portrait', 'square') and num(p.get('song_duration')) and p['song_duration'] > 0, 'shape / song_duration')
    require(all(isinstance(p.get(k), list) and 0 < len(p[k]) <= 1000 for k in ('assets', 'cuts')), 'assets / cuts')
    assets = {}
    folders = {'audio':'audio', 'image':'images'}
    if v2:
        folders['reference'] = 'references'
    for a in p['assets']:
        require(isinstance(a, dict), 'asset')
        require(ident(a.get('id')) and a['id'] not in assets and isinstance(a.get('kind'), str) and a['kind'] in folders, 'asset id / kind')
        require('filename' in a and (a['filename'] is None or leaf(a['filename'])), 'filename')
        pattern = r'\.(wav|mp3|flac|m4a|ogg)$' if a['kind'] == 'audio' else r'\.(png|jpe?g|webp)$'
        require(a['filename'] is None or re.search(pattern,a['filename'],re.I), 'extension')
        if project:
            require('path' in a and 'bytes' in a, 'path / bytes')
            if a['path'] is not None or a['bytes'] is not None:
                parts = a['path'].split('/') if isinstance(a['path'], str) else []
                require(len(parts) == 2 and parts[0] == folders[a['kind']] and leaf(parts[1]) and re.search(pattern,parts[1],re.I), 'asset path')
                require(type(a['bytes']) is int and 0 < a['bytes'] <= 9007199254740991, 'bytes')
        assets[a['id']] = a
    require('audio_id' in p and (p['audio_id'] is None or assets.get(p['audio_id'], {}).get('kind') == 'audio'), 'audio_id')
    cursor = 0
    ids = set()
    references = set()
    for c in p['cuts']:
        require(isinstance(c,dict) and ident(c.get('id')) and c['id'] not in ids, 'cut id')
        ids.add(c['id'])
        require(c.get('kind') in ('main','cutin') and string(c.get('label')) and isinstance(c.get('section'),str), 'cut kind / label')
        require(c.get('mode') in ('i2v','flf2v') and c.get('audio_mode') in ('file','none') and string(c.get('prompt')) and len(c['prompt']) <= 12000, 'mode / prompt')
        require(num(c.get('seconds')) and 1 <= c['seconds'] <= 30, 'seconds')
        require(assets.get(c.get('start_image'),{}).get('kind') == 'image', 'start_image')
        require('end_image' in c and (assets.get(c['end_image'],{}).get('kind') == 'image' if c['mode']=='flf2v' else c['end_image'] is None), 'end_image')
        require(('reference_image' in c) == v2, 'reference_image / format')
        if v2:
            ref = c['reference_image']
            if ref is not None:
                require(ident(ref) and assets.get(ref,{}).get('kind') == 'reference', 'reference_image')
                references.add(ref)
            require(not re.search(r'\bpic1\b', c['prompt'], re.I), 'prompt (pic1)')
        require(c['audio_mode'] != 'file' or p['audio_id'] is not None, 'audio')
        if c['kind'] == 'main':
            require(num(c.get('start')) and num(c.get('end')) and abs(c['start']-cursor) <= .001 and abs(c['end']-c['start']-c['seconds']) <= .001, 'timeline')
            cursor = c['end']
        else:
            require('start' in c and 'end' in c and c['start'] is None and c['end'] is None and c['audio_mode']=='none', 'cutin')
    require(all(a['id'] in references for a in p['assets'] if a['kind']=='reference'), 'unused reference')
    require(abs(cursor - p['song_duration']) <= .001, 'song coverage')
    return p


def inside(root, relative):
    root = Path(root).resolve()
    result = (root / relative).resolve()
    if not result.is_relative_to(root) or result == root:
        raise ValueError('Path leaves the project folder')
    return result
