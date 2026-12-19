"""Project-local additional shots and input choices. Never write the Prep manifest."""
import json
import math
import re

from mv_contract import LIMIT, load_json
from select_takes import checked, take_settings, write_record

INDEX = 'extra-cuts.v1.json'  # A plain <id>.json is reserved for per-cut receipts.
STALE = '作品を更新してからやり直してください / Refresh the project and try again'
MISSING = '開始・終了画像と音源を確認してください / Check start, end and audio inputs'
GROUPS = ('prompt', 'images', 'reference', 'audio', 'settings', 'seed')


def index(root, p):
    path = checked(root, 'progress', INDEX)
    if not path.exists():
        return dict(project_id=p['project_id'], serial=0, cuts=[])
    data = load_json(path)
    if (not isinstance(data, dict) or data.get('project_id') != p['project_id']
            or type(data.get('serial')) is not int or data['serial'] < 0
            or not isinstance(data.get('cuts'), list)):
        raise ValueError(STALE)
    return data


def extend(root, p):
    """Build virtual assets only after validating the unmodified project."""
    from select_images import stored
    data = index(root, p)
    ids = {c['id'].lower() for c in p['cuts']}
    for item in data['cuts']:
        key = item['id']
        if not re.fullmatch(r'AD[0-9]{3,12}', key) or key.lower() in ids or int(key[2:])>data['serial']:
            raise ValueError(STALE)
        ids.add(key.lower())
        cfg = item['initial']
        validate_inputs(cfg)
        for role in ('start', 'end'):
            path = item['images'].get(role)
            if path:
                stored(root, path)
            p['assets'].append(dict(id=':'+key+role, kind='image', path=path,
                                    bytes=item.get('sizes',{}).get(role)))
        p['cuts'].append(dict(id=key, kind='extra', label=item['label'], section=item['label'],
                              start_image=':'+key+'start', end_image=':'+key+'end',
                              initial=cfg, prompt=cfg.get('prompt',''), mode=cfg['mode'],
                              start=cfg['start'], end=cfg['end'], seconds=cfg['seconds'],
                              audio_mode=cfg['audio_mode']))
    return p


def preferences(root, cut, signature, reset=False):
    base = cut.get('initial', {})
    if reset:
        return dict(base)
    try:
        path = checked(root, 'progress', cut['id']+'.draft.json')
        if path.is_file():
            data = load_json(path)
            if data.get('fingerprint') == signature:
                prefs = {**base, **data['values']}
                if prefs.get('input_version')==1:
                    validate_inputs(prefs)
                return prefs
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {'_unreadable': True}
    return dict(base)


def validate_inputs(prefs):
    if prefs.get('mode') not in ('i2v','flf2v') or prefs.get('audio_mode') not in ('none','file'):
        raise ValueError(STALE)
    if 'song_range' in prefs:
        pair = prefs['song_range']
        if not isinstance(pair,list) or len(pair)!=2 or not all(type(t) in (int,float) and math.isfinite(t) and t>=0 for t in pair):
            raise ValueError(STALE)


def effective(original, prefs):
    # Only honour explicit new choices. Legacy drafts echoed read-only plan fields.
    mode, sound = original['mode'], original['audio_mode']
    if prefs.get('input_version') == 1:
        mode, sound = prefs.get('mode', mode), prefs.get('audio_mode', sound)
    if mode not in ('i2v','flf2v') or sound not in ('none','file'):
        raise ValueError(STALE)
    return dict(original, mode=mode, audio_mode=sound)


def apply_scene(v, prefs, cut):
    if prefs.get('_unreadable'):
        raise ValueError('下書きを初期化してください / Reset unreadable draft')
    v.update(input_version=1, mode=cut['mode'], audio_mode=cut['audio_mode'])
    v['auto_name'] = v['audio_mode']=='file'
    if prefs.get('song_range'):
        v['song_range'] = prefs['song_range']
    if v['audio_mode']=='none':
        # Retain the last used song range separately from silent clip duration.
        v['start'], v['end'] = prefs.get('song_range') or [cut['start'] or 0, cut['end'] or v['seconds']]
    if cut['mode']=='i2v':
        v['end_image']=''
    return v


def check_submission(scene, values):
    if not scene['image'] or (scene['mode']=='flf2v' and not scene['end_image']):
        raise ValueError(MISSING)
    if (values.get('mode'), values.get('audio_mode')) != (scene['mode'], scene['audio_mode']):
        raise ValueError(STALE)
    if scene['audio_mode']=='file' and not scene['audio']:
        raise ValueError(MISSING)
    return dict(values, image=scene['image'], end_image=scene['end_image'], audio=scene['audio'],
                auto_name=scene['auto_name'])


def next_id(root, plan, serial):
    ids = {cut['id'].lower() for cut in plan['cuts']}
    for sub in ('renders','progress'):
        directory = checked(root, sub)
        if directory.is_dir():
            for path in directory.iterdir():
                m = re.match(r'(AD[0-9]+)(?:_T|\.)', path.name, re.I)
                if m:
                    ids.add(m[1].lower())
    while True:
        serial += 1
        key = f'AD{serial:03d}'
        if key.lower() not in ids:
            return key, serial


def source_settings(app, req):
    if req.get('token'):
        data = take_settings(app, req)
        if data.get('repair') or not data.get('mode'):
            raise ValueError('動画生成時の設定がありません。現在の設定から複製してください / No generation settings. Copy the current cut instead.')
        data['engine'] = data.get('model','inherit')
        data['padding'] = dict(pre=data.get('pre_frames'), post=data.get('post_frames'))
        if data.get('voice')=='none':
            data['voice']='inherit'
        if data.get('reference',{}).get('technique')=='MSR V2':
            data['reference']['msr_pre']=data.get('pre_frames')
        return data
    v = app.scene(req['folder'], req['cut'])
    return dict(v, images=v['mv_context']['images'])


def duplicate(app, root, plan, req, key):
    from reference import settings
    from select_images import stored
    from workspace_media import padding
    label = str(req.get('label','')).strip() or key
    if len(label)>100:
        raise ValueError(STALE)
    opts = set(req.get('groups', GROUPS[:-1])) if req.get('cut') else set()
    if not opts.issubset(GROUPS):
        raise ValueError(STALE)
    src = source_settings(app, req) if opts else {}
    cfg = dict(mode='i2v', audio_mode='none', start=0, end=3, seconds=3, seed=-1)
    paths = {}
    if req.get('frame'):
        path = req['frame']
        if opts or not path.startswith('snapshots/') or not stored(root, path).is_file():
            raise ValueError(MISSING)
        paths['start'] = path
    if 'images' in opts:
        cfg['mode'] = src.get('mode','i2v')
        for role in ('start','end'):
            path = src.get('images',{}).get(role)
            if path and (role=='start' or cfg['mode']=='flf2v'):
                stored(root, path)
                paths[role] = path
    if 'prompt' in opts:
        cfg['prompt'] = src.get('prompt','')
    if 'reference' in opts:
        cfg['reference'] = settings(src.get('reference'))
    if 'audio' in opts:
        sound = src.get('audio_mode')=='file'
        start = float(src.get('start') or 0)
        length = float(src['end'])-start if sound else float(src['seconds'])
        if not math.isfinite(start) or start<0 or not 1<=length<=30.000001:
            raise ValueError(MISSING)
        cfg.update(audio_mode='file' if sound else 'none', start=start,
                   end=float(src.get('end') or start+length), seconds=min(30,length),
                   voice=src.get('voice','inherit') if sound else 'inherit')
    if 'settings' in opts:
        cfg.update(engine=src.get('engine','inherit'),method_choice=src.get('method','inherit'),
                   padding=padding(src.get('padding')),shape=src.get('shape',plan['shape']),
                   fit=src.get('fit','crop'))
    if 'seed' in opts:
        cfg['seed'] = src.get('seed',-1)
    sizes = {}
    for role, path in paths.items():
        file = stored(root, path)
        if file.is_file():
            sizes[role] = file.stat().st_size
    validate_inputs(cfg)
    return dict(id=key, label=label, initial=cfg, images=paths, sizes=sizes)


def dispatch(app, action, req):
    if not app.ready or app.repair_pending or app.state['phase']=='finished':
        raise RuntimeError(STALE)
    root, plan = app.project(req['folder'])
    if plan['project_id'] != req.get('project_id'):
        raise ValueError(STALE)
    data = index(root, plan)
    if action=='mv_extra_remove':
        key = req['cut']
        cut = next((c for c in plan['cuts'] if c['id']==key and c['kind']=='extra'),None)
        from mv_runtime import fingerprint
        if not cut or req.get('fingerprint')!=fingerprint(plan,cut):
            raise ValueError(STALE)
        data['cuts'] = [row for row in data['cuts'] if row['id'] != key]
    elif action=='mv_extra_create':
        key, data['serial'] = next_id(root, plan, data['serial'])
        data['cuts'].append(duplicate(app, root, plan, req, key))
    else:
        raise ValueError(STALE)
    if len(json.dumps(data, ensure_ascii=False, indent=2).encode())>LIMIT:
        raise ValueError('追加カットの保存上限です / Extra cuts exceed 2 MiB')
    write_record(checked(root, 'progress', INDEX), data)
    return dict(id=key)
