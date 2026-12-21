"""#11. Index only recognized renders and publish one verified MP4 at a time."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

from mv_preview import catalogue
from select_takes import checked, upscale_paths, write_record, STALE
from upscale_profiles import LIVE_OUTPUTS, LIVE_NAME, LIVE_HASH, OUTPUTS, live_weights, output_label

FORMAT = 'mv-upscale/1'
MODEL = '__EF_4X_SHA256__'
RECIPE = 'efrlfn4-center-bicubic-crf16/1'


def recipe(quality):
    if quality in LIVE_OUTPUTS:
        return LIVE_HASH, 'liveactionsr-quality2-center-bicubic-crf16/1'
    return MODEL, RECIPE


def stamp(path):
    if not path.exists():
        return None
    if not path.is_file() or path.is_symlink():
        raise ValueError(STALE)
    st = path.stat()
    return f'{st.st_size}:{st.st_mtime_ns}'


def output_state(root, quality, name):
    target, legacy = upscale_paths(root, quality, name)
    revision = stamp(target)
    if revision is None and legacy:
        old = stamp(legacy)
        if old is not None:
            return target, legacy, old
    return target, target, revision


def digest(path, sink=None):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            h.update(chunk)
            if sink is not None:
                sink.write(chunk)
    return h.hexdigest()


def matches(path, revision, record, key):
    old = record.get(key)
    if not old or not revision:
        return False
    if old == revision:
        return True
    # Re-mounts and folder copies can change timestamp precision. Only read
    # the entire file if the length still matches and the stamp has changed.
    return (str(old).split(':')[0] == revision.split(':')[0]
            and digest(path) == record.get(key+'_sha256'))


def inventory(app, request):
    quality = request.get('quality')
    if quality not in OUTPUTS:
        raise ValueError('Invalid resolution')
    model_hash, method = recipe(quality)
    folder = request['folder']
    root, plan = app.project(folder)
    if root != app.drive_root.resolve()/folder or root.resolve() != root:
        raise ValueError(STALE)
    ledger = checked(root, 'progress', 'upscale', quality+'.json')
    data = dict(format=FORMAT, project=plan['project_id'], quality=quality, files={})
    if ledger.exists():
        saved = json.loads(ledger.read_text(encoding='utf-8'))
        if (not isinstance(saved, dict) or not isinstance(saved.get('files'), dict)
                or any(saved.get(k) != data[k] for k in ('format','project','quality'))):
            raise ValueError('記録を確認してください / Check '+str(ledger))
        data = saved
    rows = []
    groups, _ = catalogue(root, plan)
    for group in groups:
        if not group['id']:
            continue
        for pos, item in enumerate(group['takes']):
            name, revision = item['name'], item.get('revision')
            if not item['take']:
                continue
            if not revision or revision.startswith('0:'):
                raise ValueError('動画が読み取れません / Invalid render: '+name)
            _, out, dest = output_state(root, quality, name)
            record = data['files'].get(name) or {}
            owned = matches(out, dest, record, 'output')
            ready = (owned and matches(checked(root,'renders',name), revision, record, 'source')
                     and record.get('model') == model_hash
                     and record.get('recipe') == method)
            rows.append(dict(cut=group['id'], take=item['take'], name=name, latest=pos==0,
                             revision=revision, output_name=out.name, dest=dest,
                             ready=ready, conflict=bool(dest and not owned)))
    key = json.dumps([plan['project_id'], folder, quality, rows], sort_keys=True).encode()
    return root, ledger, data, dict(rows=rows, total=len(plan['cuts']), key=hashlib.sha256(key).hexdigest())


def select(snapshot, request):
    if request.get('key') != snapshot['key']:
        raise ValueError(STALE)
    rows, scope = snapshot['rows'], request.get('scope')
    force = request.get('force', False)
    if type(force) is not bool or (force and scope != 'one'):
        raise ValueError('Invalid override')
    if scope == 'one':
        rows = [r for r in rows if r['name']==request.get('name') and r['revision']==request.get('revision')]
        if len(rows) != 1:
            raise ValueError(STALE)
    elif scope == 'latest':
        rows = [r for r in rows if r['latest']]
    elif scope != 'all':
        raise ValueError('Invalid scope')
    if not force and any(r['conflict'] for r in rows):
        raise ValueError('同名の動画を確認してください / Review existing outputs first')
    return [r for r in rows if force or not r['ready']]


def verify(root, quality, row):
    source = checked(root, 'renders', row['name'])
    target, current, revision = output_state(root, quality, row['name'])
    if (stamp(source) != row['revision'] or current.name != row['output_name']
            or revision != row['dest']):
        raise ValueError(STALE)
    return source, target, current


def publish(root, ledger, data, row, video, result, source_sha256):
    """The copy crosses volumes. Only rename completed files on the destination volume."""
    quality = data['quality']
    _, dest, current = verify(root, quality, row)
    dest.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(16)
    part = dest.with_name('.'+token+'.partial')
    backup = dest.with_name('.'+token+'.previous')
    try:
        with part.open('xb') as sink:
            output_sha256 = digest(video, sink)
        if not part.stat().st_size or part.stat().st_size != video.stat().st_size:
            raise IOError('保存サイズ不一致 / Incomplete output copy')
        verify(root, quality, row)
        if checked(root, 'progress', 'upscale', quality+'.json') != ledger:
            raise ValueError(STALE)
        if row['dest']:
            current.rename(backup)
        try:
            part.replace(dest)
            model_hash, method = recipe(quality)
            record = dict(source=row['revision'], output=stamp(dest), model=model_hash, recipe=method,
                          source_sha256=source_sha256, output_sha256=output_sha256,
                          frames=result['frames'], width=result['width'], height=result['height'])
            write_record(ledger, dict(data, files={**data['files'], row['name']:record}))
            data['files'][row['name']] = record
        except Exception:
            # A reprocessed legacy take changes names only on successful publication.
            if backup.exists():
                backup.replace(current)
            if not part.exists() and (not row['dest'] or current != dest):
                dest.unlink(missing_ok=True)
            raise
        backup.unlink(missing_ok=True)
    finally:
        part.unlink(missing_ok=True)


class UpscaleMixin:
    def upscale_folder(self, quality):
        if quality in LIVE_OUTPUTS:
            return self.drive_root/'models'/'upscale_models'
        return self.root/'efrlfn'

    def upscale_models(self):
        # Existing Colab installations can still fetch EfRLFN on demand.
        return dict(live=live_weights(self.upscale_folder('FHD2')/LIVE_NAME) is not None, ef=True)

    def dispatch(self, action, values=None):
        if action not in ('upscale_list','upscale','upscale_preview'):
            return super().dispatch(action, values)
        with self.lock:
            if (not self.ready or self.state['busy'] or self.pending_save or self.repair_pending
                    or self.state['phase']=='finished'):
                raise RuntimeError('処理と保存の完了を待ってください / Wait for jobs and saves')
            root, ledger, data, snapshot = inventory(self, values)
            if action == 'upscale_list':
                return snapshot
            if action == 'upscale_preview':
                row, = select(snapshot, dict(values, scope='one', force=True))
                if not row['ready']:
                    raise ValueError(STALE)
                _, _, path = verify(root, data['quality'], row)
                token = secrets.token_hex(16)
                self.render_reader.recent[token] = (self.drive_root, values['folder'], path)
                return dict(token=token, name=data['quality']+'/'+path.name, take=row['take'])
            queue = select(snapshot, values)
            if not queue:
                return dict(cached=True)
            quality = data['quality']
            if quality in LIVE_OUTPUTS and not self.upscale_models()['live']:
                raise ValueError('LiveActionSR Quality が未配置または不一致です / Check quality.safetensors')
            label = output_label(quality)
            self.deletion = None
            self.cancel.clear()
            self.elapsed_offset = 0
            self.state.update(busy=True, operation='upscale', phase='preparing', error='', result=None,
                              started=time.monotonic(), elapsed_seconds=None, frame_plan=None, workspace_job=None,
                              performance=None, last_seed=None, upscale_done=0, upscale_name='',
                              upscale_cut=None, upscale_take=None, upscale_total=len(queue), upscale_quality=data['quality'],
                              message=f'{label} を準備中 / Preparing {label}')
            try:
                self.pool.submit(self.upscale_job, root, ledger, data, queue)
            except BaseException:
                self.state['busy'] = False
                raise
            return dict(count=len(queue))

    def upscale_job(self, root, ledger, data, queue):
        quality, total, done = data['quality'], len(queue), 0
        phase, error, message = 'error', '', 'アップスケール失敗 / Upscale failed'
        output = label = output_label(quality)
        try:
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                tmp = Path(tmp)
                source, video = tmp/'source.mp4', tmp/'output.mp4'
                worker = Path(__file__).with_name('upscale_worker.py')
                args = [sys.executable, '-X', 'utf8', '-u', worker, self.drive_root, self.upscale_folder(quality), tmp, quality]
                with (tmp/'worker.log').open('wb') as log, subprocess.Popen(
                        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                        text=True, encoding='utf-8') as proc:
                    try:
                        for row in queue:
                            self.check_cancel()
                            label = f"{output} · {done+1}/{total} · {row['cut']} T{row['take']:02}"
                            self.update(phase='upscaling', message=label, upscale_name=row['name'],
                                        upscale_cut=row['cut'], upscale_take=row['take'])
                            original, _, _ = verify(root, quality, row)
                            with source.open('wb') as sink:
                                source_sha256 = digest(original, sink)
                            self.check_cancel()
                            proc.stdin.write('run\n')
                            proc.stdin.flush()
                            for line in proc.stdout:
                                self.check_cancel()
                                info = json.loads(line)
                                if 'error' in info:
                                    raise RuntimeError(info['error'])
                                if 'frames' in info:
                                    break
                                if 'frame' in info:
                                    self.update(message=f"{label} · {info['fps']} fps · {info['frame']}/{info['total']}")
                            else:
                                raise RuntimeError('Upscale worker stopped')
                            self.check_cancel()
                            self.update(phase='saving', message='保存中 '+label+' / Saving '+label)
                            publish(root, ledger, data, row, video, info, source_sha256)
                            done += 1
                            self.update(upscale_done=done)
                            video.unlink()
                    finally:
                        (tmp/'stop').touch()
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=12)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
            phase = 'complete'
            message = f'{output} · {done}件を保存 / Saved {done} · {output}'
        except InterruptedError:
            phase = 'cancelled'
            message = f'中止 · 保存済み {done}/{total} / Cancelled · Saved {done}/{total}'
        except Exception as exc:
            error = label+' · '+str(exc)
        finally:
            self.update(busy=False, phase=phase, error=error, message=message, upscale_name='',
                        elapsed_seconds=self.operation_elapsed())
