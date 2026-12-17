"""Project image overrides. The plan and the original image files stay untouched."""
import base64
from datetime import datetime, timezone
import io
import re
import secrets
import shutil

from mv_contract import inside, load_json
from select_takes import checked, write_record

INDEX = 'input-images.v1.json'
ROLES = {'start':'start_image', 'end':'end_image'}
SNAP = re.compile(r'\d{8}T\d{12}Z_[a-zA-Z0-9_-]{1,100}_\d{1,10}ms_[a-f0-9]{12}\.png')
PC = re.compile(r'[a-f0-9]{32}\.(?:png|jpg|webp|bmp)')
STALE = '画像設定が変わりました。作品を更新してください / Refresh the project before changing images'
INVALID = '画像を確認してください / Invalid image'
PAGE = 6


def choices(root, plan):
    index = checked(root, 'progress', INDEX)
    if not index.exists():
        return {}
    data = load_json(index)
    if not isinstance(data, dict) or data.get('project_id') != plan['project_id']:
        raise ValueError(STALE)
    rows = data.get('cuts')
    if not isinstance(rows, dict):
        raise ValueError(STALE)
    return rows


def stored(root, relative):
    if not isinstance(relative, str):
        raise ValueError(INVALID)
    folder, _, name = relative.partition('/')
    pattern = {'snapshots':SNAP, 'replacements':PC}.get(folder)
    if not pattern or not pattern.fullmatch(name):
        raise ValueError(INVALID)
    return checked(root, folder, name)


def bindings(cut, rows, signature):
    saved = rows.get(cut['id'], {})
    if saved.get('fingerprint') != signature:
        return {}
    return {slot:saved[slot] for slot, key in ROLES.items() if cut.get(key) and slot in saved}


def bind_images(root, original, rows, signature, available):
    # Each override gets a distinct thumbnail key. The original asset ID may
    # also be in use by a neighbour, or by the other endpoint of this cut.
    bound = bindings(original, rows, signature)
    cut = dict(original, image_overrides=bound)
    for role, relative in bound.items():
        path = stored(root, relative)
        key = '@'+relative
        cut[ROLES[role]] = key
        if path.is_file() and path.stat().st_size:
            available[key] = str(path)
    return cut


def extra_stills(root, plan):
    from mv_runtime import fingerprint
    rows = choices(root, plan)
    if not rows:
        return
    for cut in plan['cuts']:
        if cut['id'] in rows:
            for relative in bindings(cut, rows, fingerprint(plan,cut)).values():
                stored(root, relative)
                yield dict(id='@'+relative, kind='image', path=relative)


def preview(path, size):
    from PIL import Image, ImageOps
    try:
        if not path or not path.is_file() or not 0 < path.stat().st_size <= 20*1024**2:
            return ''
        with Image.open(path) as im:
            if im.width * im.height > 40_000_000:
                return ''
            im.draft('RGB', (size,size))
            im.thumbnail((size,size), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            ImageOps.exif_transpose(im).convert('RGB').save(buf, 'JPEG', quality=86)
            return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    except (OSError, ValueError, Image.DecompressionBombError):
        return ''


def gallery(root, plan, cut, role, bound, v):
    directory = checked(root, 'snapshots')
    files = sorted((p.name for p in directory.iterdir() if SNAP.fullmatch(p.name)
                    and not p.is_symlink() and p.is_file()), reverse=True) if directory.is_dir() else []
    offset = min(max(0,int(v.get('offset',0))), max(0,len(files)-1)//PAGE*PAGE)
    result = dict(total=len(files), offset=offset, page=PAGE, items=[])
    if v.get('initial'):
        original = next(a for a in plan['assets'] if a['id']==cut[ROLES[role]])
        path = inside(root,original['path']) if original.get('path') else None
        result['original'] = preview(path,640)
        result['current'] = preview(stored(root,bound[role]),640) if role in bound else ''
    for name in files[offset:offset+PAGE]:
        path = checked(root,'snapshots',name)
        tag, ms, _ = name.split('_',1)[1].rsplit('_',2)
        result['items'].append(dict(name=name, label=f'{tag} · {int(ms[:-2])/1000:.3f}s', src=preview(path,256)))
    return result


def store_upload(app, root, v, snapshot=False):
    """Only consume completed image uploads, never client-supplied file paths."""
    from PIL import Image
    identifier = v.get('upload')
    if not isinstance(identifier,str) or not re.fullmatch('[0-9a-f]{32}',identifier):
        raise ValueError(INVALID)
    with app.uploads.lock:
        app.uploads._expire()
        item = app.uploads.completed.get(identifier)
        if not item or item['suffix'] not in {'.jpg','.jpeg','.png','.webp','.bmp'}:
            raise ValueError(INVALID)
        source = item['path']
        if source.is_symlink() or source.stat().st_size != item['size']:
            raise ValueError(INVALID)
        with Image.open(source) as im:
            ext = {'JPEG':'jpg','PNG':'png','WEBP':'webp','BMP':'bmp'}.get(im.format)
            if not ext or im.width*im.height>40_000_000 or getattr(im,'is_animated',False):
                raise ValueError(INVALID)
            if snapshot and ext!='png':
                raise ValueError(INVALID)
            im.load()
        if snapshot:
            tag, ms = v.get('tag'), v.get('ms')
            if not isinstance(tag,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',tag) or type(ms)!=int or not 0<=ms<10**10:
                raise ValueError(INVALID)
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            relative = f'snapshots/{stamp}_{tag}_{ms}ms_{secrets.token_hex(6)}.png'
        else:
            relative = 'replacements/'+secrets.token_hex(16)+'.'+ext
        target = stored(root,relative)
        target.parent.mkdir(parents=True,exist_ok=True)
        temp = target.with_suffix('.part')
        try:
            with temp.open('xb') as out, source.open('rb') as inp:
                shutil.copyfileobj(inp,out,length=512*1024)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
        return relative


def dispatch(app, action, v):
    from mv_runtime import fingerprint
    if not app.ready or app.repair_pending or app.state['phase']=='finished':
        raise RuntimeError('接続と保存状態を確認 / Check session and pending saves')
    root, plan = app.project(v['folder'])
    if plan['project_id']!=v.get('project_id'):
        raise ValueError(STALE)
    if action=='mv_image_snapshot':
        return dict(path=store_upload(app, root, v, True))
    cut = next((c for c in plan['cuts'] if c['id']==v.get('cut')), None)
    role = v.get('role')
    if not cut or role not in ROLES or not cut.get(ROLES[role]):
        raise ValueError(INVALID)
    signature = fingerprint(plan,cut)
    rows = choices(root, plan)
    bound = bindings(cut, rows, signature)
    if v.get('fingerprint')!=signature or v.get('expected')!=bound:
        raise ValueError(STALE)
    if action=='mv_image_gallery':
        return gallery(root,plan,cut,role,bound,v)
    if action!='mv_image_set':
        raise ValueError(INVALID)
    kind = v.get('kind')
    if kind=='original':
        asset = next(a for a in plan['assets'] if a['id']==cut[ROLES[role]])
        if not asset.get('path') or not preview(inside(root,asset['path']),128):
            raise ValueError('元画像がありません / Original image unavailable')
        bound.pop(role,None)
    elif kind=='snapshot':
        relative = 'snapshots/'+v['name']
        if not preview(stored(root,relative),128):
            raise ValueError(INVALID)
        bound[role]=relative
    elif kind=='pc':
        bound[role]=store_upload(app,root,v)
    else:
        raise ValueError(INVALID)
    if bound:
        rows[cut['id']]=dict(fingerprint=signature,**bound)
    else:
        rows.pop(cut['id'],None)
    write_record(checked(root,'progress',INDEX),dict(project_id=plan['project_id'],cuts=rows))
    return dict(images=bound)
