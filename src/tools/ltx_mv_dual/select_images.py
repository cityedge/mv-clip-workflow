"""Project image overrides. The plan and the original image files stay untouched."""
import base64
from datetime import datetime, timezone
import io
import re
import secrets
import shutil

from mv_contract import inside, leaf, load_json
from select_takes import checked, write_record

INDEX = 'input-images.v1.json'
ROLES = {'start':'start_image', 'end':'end_image'}
SNAP = re.compile(r'\d{8}T\d{12}Z_[a-zA-Z0-9_-]{1,100}_\d{1,10}ms_[a-f0-9]{12}\.png')
STILL_FOLDERS = ('images', 'references', 'replacements', 'snapshots')
STILL_PAGE = 12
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


def allowed(name):
    return (isinstance(name, str) and not name.startswith('.')
            and not any(c in name for c in '/\\:\x00')
            and name.lower().endswith(('.png','.jpg','.jpeg','.webp','.bmp')))


def stored(root, relative):
    if not isinstance(relative, str):
        raise ValueError(INVALID)
    folder, _, name = relative.partition('/')
    if folder not in STILL_FOLDERS or not allowed(name):
        raise ValueError(INVALID)
    return checked(root, folder, name)


def bindings(cut, rows, signature):
    saved = rows.get(cut['id'], {})
    if saved.get('fingerprint') != signature:
        return {}
    # An I2V shot can gain an end image. Keep it available across mode switches.
    return {slot:saved[slot] for slot in ROLES if slot in saved}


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


def preview(path, size, metadata=None):
    from PIL import Image, ImageOps
    try:
        if not path or not path.is_file() or not 0 < path.stat().st_size <= 20*1024**2:
            return ''
        with Image.open(path) as im:
            if im.width * im.height > 40_000_000:
                return ''
            if metadata is not None:
                metadata.update(width=im.width, height=im.height, bytes=path.stat().st_size)
            im.draft('RGB', (size,size))
            im.thumbnail((size,size), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            ImageOps.exif_transpose(im).convert('RGB').save(buf, 'JPEG', quality=86)
            return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    except (OSError, ValueError, Image.DecompressionBombError):
        return ''


def still_names(root, directory):
    if directory not in STILL_FOLDERS:
        raise ValueError(INVALID)
    base = checked(root, directory)
    files = []
    recent = directory in ('snapshots', 'replacements')
    if base.is_dir():
        for path in base.iterdir():
            if not allowed(path.name) or path.is_symlink() or not path.is_file():
                continue
            try:
                stamp = path.stat().st_mtime_ns if recent else 0
            except FileNotFoundError:
                continue
            files.append((-stamp, path.name.casefold(), path.name))
    return [row[2] for row in sorted(files)]


def stills(app, request):
    """Browse project files without changing bindings or opening a whole folder of images."""
    directory = request.get('directory')
    if directory not in STILL_FOLDERS or not app.ready or app.state['phase']=='finished':
        raise ValueError(INVALID)
    root, plan = app.project(request['folder'])
    if plan['project_id'] != request.get('project_id'):
        raise ValueError(STALE)
    if 'names' not in request:
        files = still_names(root, directory)
        offset = min(max(0, int(request.get('page',0))), max(0,len(files)-1)//STILL_PAGE)*STILL_PAGE
        return dict(total=len(files), offset=offset, limit=STILL_PAGE,
                    names=files[offset:offset+STILL_PAGE])

    names = request['names']
    large = request.get('large') is True
    if not isinstance(names, list) or not 1 <= len(names) <= (1 if large else 3):
        raise ValueError(INVALID)
    items = []
    for name in names:
        if not allowed(name):
            raise ValueError(INVALID)
        item = dict(name=name)
        item['src'] = preview(checked(root, directory, name), 1600 if large else 260, item)
        items.append(item)
    return items


def gallery(root, plan, cut, role, bound, v):
    directory = v.get('directory','snapshots')
    files = still_names(root, directory)
    offset = min(max(0,int(v.get('offset',0))), max(0,len(files)-1)//PAGE*PAGE)
    result = dict(total=len(files), offset=offset, page=PAGE, items=[])
    if v.get('initial') and role in ROLES:
        original = next((a for a in plan['assets'] if a['id']==cut[ROLES[role]]), {})
        path = inside(root,original['path']) if original.get('path') else None
        result['original'] = preview(path,640)
        result['current'] = preview(stored(root,bound[role]),640) if role in bound else ''
    elif v.get('initial'):
        name = v.get('current')
        result['current'] = preview(checked(root,'references',name),640) if allowed(name) else ''
    for name in files[offset:offset+PAGE]:
        path = checked(root,directory,name)
        label = name
        if directory=='snapshots' and SNAP.fullmatch(name):
            tag, ms, _ = name.split('_',1)[1].rsplit('_',2)
            label = f'{tag} · {int(ms[:-2])/1000:.3f}s'
        result['items'].append(dict(name=name, label=label, src=preview(path,256)))
    return result


def save_portrait(root, name, ext, source):
    suffix = name.rpartition('.')[2].lower()
    if (not leaf(name) or ext not in ('png','jpg','webp') or
            ext != ('jpg' if suffix == 'jpeg' else suffix)):
        raise ValueError('画像名と形式を確認してください / Check portrait filename and format')
    folder = checked(root, 'references')
    folder.mkdir(exist_ok=True)
    taken = {p.name.casefold() for p in folder.iterdir()}
    stem, dot, ending = name.rpartition('.')
    for number in range(1, 10001):
        tail = (f' ({number})' if number > 1 else '') + dot + ending
        candidate = stem[:180-len(tail)] + tail
        if candidate.casefold() in taken:
            continue
        target = checked(root, 'references', candidate)
        try:
            stream = target.open('xb')
        except FileExistsError:
            continue
        try:
            with stream:
                source.seek(0)
                shutil.copyfileobj(source, stream, length=512*1024)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return candidate
    raise ValueError('別のファイル名を選んでください / Choose another filename')


def project_image(root, v):
    from PIL import Image
    directory, name = v.get('directory'), v.get('name')
    if directory not in STILL_FOLDERS or not allowed(name):
        raise ValueError(INVALID)
    path = checked(root, directory, name)
    if not path.is_file() or not 0 < path.stat().st_size <= 20*1024**2:
        raise ValueError(INVALID)
    with Image.open(path) as im:
        ext = {'JPEG':'jpg','PNG':'png','WEBP':'webp','BMP':'bmp'}.get(im.format)
        if not ext or im.width*im.height>40_000_000 or getattr(im,'is_animated',False):
            raise ValueError(INVALID)
        im.load()
    return path, ext


def project_portrait(root, v):
    """Reference settings store a filename in references/. Reuse identical files there."""
    from PIL import Image
    from reference import images
    source, ext = project_image(root, v)
    candidates = images(root)
    if v['directory']=='references' and source.name in candidates and ext!='bmp':
        return source.name
    converted = None
    if ext=='bmp':
        converted = io.BytesIO()
        with Image.open(source) as im:
            im.save(converted, 'PNG')
        ext = 'png'
    size = converted.tell() if converted else source.stat().st_size
    if size > 20*1024**2:
        raise ValueError(INVALID)
    with (converted or source.open('rb')) as src:
        for name in candidates:
            target = checked(root, 'references', name)
            if target.stat().st_size != size:
                continue
            src.seek(0)
            with target.open('rb') as dst:
                while True:
                    chunk = src.read(512*1024)
                    if chunk != dst.read(512*1024):
                        break
                    if not chunk:
                        return name
        name = source.name
        if source.suffix.lower().lstrip('.').replace('jpeg','jpg') != ext:
            name = source.stem+'.'+ext
        if not leaf(name):
            name = 'portrait_'+secrets.token_hex(6)+'.'+ext
        return save_portrait(root, name, ext, src)


def store_upload(app, root, v, snapshot=False, portrait=False):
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
        if portrait:
            with source.open('rb') as stream:
                return save_portrait(root, item['name'], ext, stream)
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
    if action=='mv_image_portrait':
        from reference import images
        name = project_portrait(root,v) if v.get('kind')=='project' else store_upload(app, root, v, portrait=True)
        return dict(name=name, files=images(root))
    if action=='mv_image_snapshot':
        return dict(path=store_upload(app, root, v, True))
    cut = next((c for c in plan['cuts'] if c['id']==v.get('cut')), None)
    role = v.get('role')
    if action=='mv_image_gallery' and cut and role in ('reference','repair'):
        return gallery(root,plan,cut,role,{},v)
    if not cut or role not in ROLES:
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
        asset = next((a for a in plan['assets'] if a['id']==cut[ROLES[role]]), {})
        if not asset.get('path') or not preview(inside(root,asset['path']),128):
            raise ValueError('元画像がありません / Original image unavailable')
        bound.pop(role,None)
    elif kind=='snapshot':
        if not isinstance(v.get('name'),str) or not SNAP.fullmatch(v['name']):
            raise ValueError(INVALID)
        relative = 'snapshots/'+v['name']
        if not preview(stored(root,relative),128):
            raise ValueError(INVALID)
        bound[role]=relative
    elif kind=='project':
        path, _ = project_image(root,v)
        relative = path.relative_to(root).as_posix()
        asset = next((a for a in plan['assets'] if a['id']==cut[ROLES[role]]), {})
        if relative == asset.get('path'):
            bound.pop(role,None)
        else:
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
