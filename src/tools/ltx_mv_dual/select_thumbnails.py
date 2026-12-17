"""Colab 11. Disposable, versioned JPEGs next to the project's renders directory."""
import base64
import hashlib
import io
import threading
import uuid

from mv_contract import inside
from select_takes import attach_seeds
from workspace_media import WorkspaceReader

MAX_JPEG = 1024 * 1024
PREFIX = 'data:image/jpeg;base64,'


def revision(stat):
    # Keep nanosecond timestamps out of JavaScript floating-point numbers.
    return f'{stat.st_size}:{stat.st_mtime_ns}'


def location(video):
    root = video.parent.parent
    if video.parent.name != 'renders' or video.resolve() != video:
        raise ValueError('Invalid render path')
    target = root/'thumbnails'/video.with_suffix('.jpg').name
    if target.resolve() != target or target.is_symlink():
        raise ValueError('Invalid thumbnail path')
    return target


def signature(key, jpeg):
    # Store the source stamp and checksum in a standard JPEG comment. No index
    # or sidecar to keep in sync across saves, retries and manual file changes.
    return b'MV11/1 '+key.encode('ascii')+b' '+hashlib.sha256(jpeg).hexdigest().encode('ascii')


def cached(video, key):
    try:
        with location(video).open('rb') as f:
            raw = f.read(MAX_JPEG + 1)
        if len(raw)>MAX_JPEG or not raw.startswith(b'\xff\xd8\xff\xfe') or not raw.endswith(b'\xff\xd9'):
            return None
        end = 4 + int.from_bytes(raw[4:6], 'big')
        jpeg = raw[:2]+raw[end:]
        if raw[6:end] == signature(key, jpeg):
            return PREFIX+base64.b64encode(jpeg).decode('ascii')
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def store(video, key, src):
    target = location(video)
    jpeg = base64.b64decode(src[len(PREFIX):], validate=True)
    if len(jpeg)>MAX_JPEG-160 or not jpeg.startswith(b'\xff\xd8') or not jpeg.endswith(b'\xff\xd9'):
        return
    note = signature(key, jpeg)
    target.parent.mkdir(exist_ok=True)
    temp = target.with_name('.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('xb') as out:
            out.write(jpeg[:2]+b'\xff\xfe'+(len(note)+2).to_bytes(2,'big')+note+jpeg[2:])
        if revision(video.stat()) == key and location(video)==target:
            temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def cache_saved(local, video):
    """Both normal and repaired takes still have their final, trimmed local MP4."""
    try:
        stat = video.stat()
        if stat.st_size != local.stat().st_size:
            return
        data = WorkspaceReader.first_frame(local, threading.Event(), timeout=4)
        if data:
            data['revision'] = revision(stat)
            store(video, data['revision'], data['src'])
            return data
    except Exception:
        # The MP4 is already committed. Never turn a cache failure into a save retry.
        pass


def still_frame(path, key):
    from PIL import Image, ImageOps
    stat = path.stat()
    if stat.st_size > 20*1024**2 or revision(stat)!=key:
        return None
    with Image.open(path) as image:
        image.draft('RGB', (640,640))
        image.thumbnail((640,640), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        ImageOps.exif_transpose(image).convert('RGB').save(buf, format='JPEG', quality=86)
    return dict(src=PREFIX+base64.b64encode(buf.getvalue()).decode('ascii'))


class ThumbnailReader(WorkspaceReader):
    def __init__(self):
        super().__init__()
        self.stills = {}
        self.seed_index = None

    def register(self, drive, folder, path, cut, tag, method):
        item = super().register(drive, folder, path, cut, tag, method)
        if item:
            try:
                item['revision'] = revision(path.stat())
            except OSError:
                pass
        return item

    @staticmethod
    def first_frame(path, stopped):
        if stopped.is_set():
            return
        stat = path.stat()
        key = revision(stat)
        src = cached(path, key)
        if src:
            return dict(src=src, bytes=stat.st_size, revision=key)
        data = WorkspaceReader.first_frame(path, stopped)
        if data and not stopped.is_set():
            data['revision'] = key
            try:
                store(path, key, data['src'])
            except Exception:
                pass  # Read-only projects can still preview the extracted frame.
            return data

    def read(self, app, drive_root, request, stopped):
        op, folder = request['op'], request['folder']
        args = request.get('args') or {}
        if op == 'list':
            groups = super().read(app, drive_root, request, stopped)
            self.stills = {}
            if stopped.is_set() or groups is None:
                return groups
            root, plan = app.project(folder)
            cached_index, self.seed_index = self.seed_index, None
            seeds = cached_index[2] if cached_index and cached_index[:2]==(root,plan['project_id']) else {}
            attach_seeds(root, plan['project_id'], groups, seeds, stopped)
            if not args.get('with_images') or stopped.is_set():
                return groups
            images = {}
            from select_images import extra_stills
            for asset in [*plan['assets'], *extra_stills(root, plan)]:
                if stopped.is_set():
                    return
                if asset['kind']!='image' or not asset.get('path'):
                    continue
                try:
                    path = inside(root, asset['path'])
                    key = revision(path.stat())
                except (OSError, ValueError):
                    continue
                token = uuid.uuid4().hex
                self.stills[token] = (path,key)
                images[asset['id']] = dict(token=token, name=asset['path'], revision=key)
            return dict(groups=groups, images=images)
        if op!='covers':
            return super().read(app, drive_root, request, stopped)
        if self.scope!=(drive_root,folder) or app.drive_root!=drive_root:
            raise ValueError('Refresh the preview list')
        # Same single-flight worker as playback. Only server-issued tokens are
        # accepted. A foreground action or generation can interrupt a small batch.
        result = {}
        for token in args['tokens'][:4]:
            if stopped.is_set() or app.state['busy']:
                break
            try:
                if token in self.stills:
                    path, key = self.stills[token]
                    value = still_frame(self.checked(path), key)
                else:
                    req = dict(request, op='first_frame', args={'result_id':token})
                    value = super().read(app, drive_root, req, stopped)
                if value and not stopped.is_set():
                    result[token] = value
            except Exception:
                continue  # One removed or broken source must not block other cuts.
        return result
