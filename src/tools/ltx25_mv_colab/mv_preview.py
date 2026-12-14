"""Read-only, single-flight access to finished MP4s in one selected MV project."""
from concurrent.futures import ThreadPoolExecutor, wait
import hashlib
import os
from pathlib import Path
import re
import threading
import uuid

from ltx25_download import DownloadManager
from mv_contract import inside


def take_prefix(cut_id):
    if len(cut_id) <= 24:
        return cut_id
    return cut_id[:15] + '_' + hashlib.sha256(cut_id.encode()).hexdigest()[:8]


def catalogue(root, plan, stopped=None):
    directory = inside(root, 'renders')
    if directory != root.resolve()/'renders' or not directory.is_dir():
        return [], {}
    # Include old 24-character prefixes, but never guess between ambiguous cuts.
    prefixes = {}
    groups = {}
    for cut in plan['cuts']:
        key = cut['id']
        groups[key] = dict(id=key, section=cut['section'], kind=cut['kind'], takes=[])
        for prefix in (take_prefix(key), key[:24]):
            prefixes.setdefault(prefix.casefold(), set()).add(key)
    groups[''] = dict(id='', section='', kind='other', takes=[])
    paths = {}
    newest = None
    with os.scandir(directory) as entries:
        for entry in entries:
            if stopped is not None and stopped.is_set():
                return [], {}
            name = entry.name
            if not name.lower().endswith('.mp4') or not entry.is_file(follow_symlinks=False):
                continue
            token = uuid.uuid4().hex
            paths[token] = Path(entry.path)
            item = dict(token=token, name=name, take=0)
            # Compare the actual timestamps on the mount, including unrelated and older takes.
            try:
                stamp = (entry.stat(follow_symlinks=False).st_mtime_ns, name)
                if newest is None or stamp > newest[0]:
                    newest = (stamp, item)
            except OSError:
                pass  # A missing timestamp must not hide the other videos.
            match = re.fullmatch(r'(.{1,24}?)_T([0-9]+)_(.+)\.mp4', name, re.I)
            ids = prefixes.get(match[1].casefold(), set()) if match else set()
            key = next(iter(ids)) if len(ids)==1 else ''
            if key:
                item['take'] = int(match[2])
                tag = re.match(r'(LTX25|LTX23)_(F8_)?', match[3], re.I)
                if tag:
                    item.update(model=tag[1].upper(), method='full8' if tag[2] else '8plus3')
            groups[key]['takes'].append(item)
    if newest:
        newest[1]['newest'] = True
    for group in groups.values():
        group['takes'].sort(key=lambda item: (-item['take'], item['name'].casefold()))
    return [g for g in groups.values() if g['takes']], paths


class RenderReader:
    """No Drive I/O under the generation lock or on the notebook callback thread."""
    def __init__(self):
        self.lock = threading.Lock()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='mv-preview')
        self.future = None
        self.ticket = None
        self.stopped = None
        self.scope = None
        self.paths = {}
        self.transfer = DownloadManager()

    def dispatch(self, app, request):
        ticket = request['ticket']
        if not isinstance(ticket, str) or not re.fullmatch('[a-f0-9]{32}',ticket):
            raise ValueError('Invalid preview request')
        with self.lock:
            if request['op'] == 'abort':
                # No generation lock or Drive wait. A late abort must never affect a newer ticket.
                if self.future is not None and ticket == self.ticket:
                    self.stopped.set()
                    self.ticket = None
                    self.future.cancel()
                return {'value':None}
            if request.get('poll'):
                if self.future is None or ticket != self.ticket:
                    raise ValueError('再生をやり直してください / Restart preview')
            else:
                if self.future is not None and not self.future.done():
                    return {'wait':'retry'}
                if request['op'] != 'download_close':
                    if app.state['phase']=='finished':
                        raise RuntimeError('終了済み / Session finished')
                    if (app.state['busy'] and (app.state['phase']!='generating' or app.cancel.is_set())):
                        return {'wait':'generation'}
                self.ticket = ticket
                self.stopped = threading.Event()
                self.future = self.worker.submit(self.read, app, app.drive_root, request, self.stopped)
            # A warm, local chunk normally needs only one RPC. Never wait on a slow mount.
            if not wait([self.future],timeout=0 if request.get('poll') else 0.008).done:
                return {'wait':'poll'}
            job, self.future = self.future, None
            return {'value':job.result()}

    def read(self, app, drive_root, request, stopped):
        op, folder = request['op'], request['folder']
        if op == 'list':
            root, plan = app.project(folder)
            if stopped.is_set():
                return
            groups, paths = catalogue(root, plan, stopped)
            if stopped.is_set():
                return
            if drive_root != app.drive_root:
                raise RuntimeError('作品を選び直してください / Reselect project')
            self.scope = (drive_root,folder)
            self.paths = paths
            self.transfer = DownloadManager()
            return groups
        if self.scope != (drive_root, folder) or drive_root != app.drive_root:
            raise ValueError('一覧を更新してください / Refresh the preview list')
        values = request['args']
        if op == 'download_begin':
            # Only one preview file is transferred at a time, even after cancellation.
            self.transfer = DownloadManager()
        elif op == 'download_chunk':
            session = self.transfer.sessions.get(values.get('id'))
            if session:
                self.checked(session['path'])
        elif op != 'download_close':
            raise ValueError('Invalid preview operation')
        if stopped.is_set():
            return
        result = self.transfer.dispatch(op,values,lambda token,kind:self.checked(self.paths.get(token)))
        # A mounted file read already in progress may finish after the browser has moved on.
        if stopped.is_set():
            self.transfer = DownloadManager()
            return
        return result

    @staticmethod
    def checked(path):
        if path is None or path.is_symlink() or path.resolve()!=path or not path.is_file():
            raise ValueError('動画を確認できません。一覧を更新してください / Video unavailable. Refresh the list.')
        return path
