"""#11 take numbering, seed history and two-step deletion."""
import hashlib
import json
import re
import secrets
import time

from mv_contract import load_json
from mv_preview import catalogue
from upscale_profiles import OUTPUTS, LIVE_OUTPUTS

STALE = 'テイクが変更されました。動画一覧を更新してください / Takes changed. Refresh videos.'
LAST = '最後の1テイクは削除できません / Keep at least one take per cut'
COUNTERS = 'take-numbers.v1.json'


def checked(root, *parts):
    path = root.joinpath(*parts)
    if path.resolve() != path or path.is_symlink() or not path.is_relative_to(root):
        raise ValueError(STALE)
    return path


def upscale_paths(root, quality, name):
    """Derive both filenames from the render, never from a request or ledger."""
    # Match the same prefix as mv_preview.catalogue. Leave the timing suffix intact.
    prefix = re.match(r'.{1,24}?_T[0-9]+_', name, re.I)
    if not prefix or quality not in OUTPUTS:
        raise ValueError(STALE)
    tail = name[prefix.end():]
    tag = 'UP_'+quality+'_'
    target = checked(root, 'upscaled', quality, prefix[0]+tag+tail)
    # A tagged copy imported into renders must not claim another take's output.
    legacy = None if quality in LIVE_OUTPUTS or tail.upper().startswith(tag) else checked(root, 'upscaled', quality, name)
    return target, legacy


def write_record(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name('.'+secrets.token_hex(16)+'.tmp')
    try:
        with temp.open('x', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def numbers(root, observed, reserve=None):
    """Monotone per-cut counters, independent of the current highest surviving take."""
    path = checked(root, 'progress', COUNTERS)
    data = load_json(path) if path.exists() else {}
    if not isinstance(data, dict) or any(type(n) is not int or n < 0 for n in data.values()):
        raise ValueError('テイク番号の記録を確認してください / Invalid take counter file')
    changed = False
    for key, value in observed.items():
        if data.get(key, 0) < value:
            data[key] = value
            changed = True
    if reserve is not None:
        data[reserve] = data.get(reserve, 0) + 1
        changed = True
    if changed:
        write_record(path, data)
    return data.get(reserve)


def observe(root, plan):
    groups, _ = catalogue(root, plan)
    numbers(root, {g['id']:g['takes'][0]['take'] for g in groups if g['id']})


def keep_success(record):
    # Save the preceding take's actual provenance before a new render supersedes it.
    last = record.get('last_success') or {}
    dest = last.get('destination')
    if dest:
        record.setdefault('previous_takes', {})[dest] = last


def valid_seed(value):
    return type(value) is int and 0 <= value < 2**53


def recorded_seeds(record):
    """Use exact output names. A draft or an inferred replacement proves no seed."""
    found = {}
    if not isinstance(record, dict):
        return found
    past = record.get('previous_takes')
    rows = list(past.items()) if isinstance(past, dict) else []
    rows.append((None, record.get('last_success')))
    for key, row in rows:
        if not isinstance(row, dict) or row.get('inferred') or not valid_seed(row.get('seed')):
            continue
        dest = row.get('destination')
        if isinstance(dest, str) and dest.startswith('renders/') and key in (None, dest):
            found[dest[8:]] = (row['seed'], row.get('video_bytes'))
    return found


def optional_progress(root, name):
    try:
        value = load_json(checked(root, 'progress', name))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def repair_info(root, project_id, cut, name):
    if not re.match(r'^.{1,24}?_T\d+_LTX2[35]_FIX_', name, re.I):
        return {}
    info = optional_progress(root, name[:-4].rsplit('_FIX_',1)[0]+'.repair.json')
    opt = info.get('options')
    if (info.get('project_id')==project_id and info.get('destination')==name
            and isinstance(opt,dict) and opt.get('cut')==cut and valid_seed(info.get('seed'))):
        return info
    return {}


def source_seed(root, project_id, cut, name):
    """Keep the LTX seed on a repair even if the source is deleted afterwards."""
    info = repair_info(root, project_id, cut, name)
    if info:
        try:
            if info.get('video_bytes') not in (None,checked(root,'renders',name).stat().st_size):
                return None
        except (OSError, ValueError):
            return None
        if valid_seed(info.get('source_seed')):
            return info['source_seed']
    original = info['options'].get('source') if info else name
    if not isinstance(original,str):
        return None
    seeds = recorded_seeds(optional_progress(root, cut+'.json'))
    if original in seeds:
        seed, size = seeds[original]
        try:
            if size is None or checked(root,'renders',original).stat().st_size==size:
                return seed
        except (OSError, ValueError):
            pass
    return None


def attach_seeds(root, project_id, groups, index, stopped):
    """Enrich preview rows only. Never read progress on the generation hot path."""
    for group in groups:
        cut = group['id']
        if not cut:
            continue
        if stopped.is_set():
            return
        seeds = index.get(cut)
        if seeds is None:
            seeds = recorded_seeds(optional_progress(root, cut+'.json'))
        sizes = {t['name']:t.get('revision','').partition(':')[0] for t in group['takes']}
        known = {name:seed for name,(seed,size) in seeds.items()
                 if name in sizes and (size is None or str(size)==sizes[name])}
        for take in group['takes']:
            name = take['name']
            if name in known:
                take['seed'] = known[name]
                continue
            if stopped.is_set():
                return
            info = repair_info(root, project_id, cut, name)
            if not info or ('video_bytes' in info and str(info['video_bytes'])!=sizes[name]):
                continue
            take['repair_seed'] = info['seed']
            original = info['options'].get('source')
            if valid_seed(info.get('source_seed')):
                take['source_seed'] = info['source_seed']
            elif isinstance(original,str) and original in known:
                take['source_seed'] = known[original]


def remaining_record(record, removed, remaining):
    history = record.get('previous_takes', {})
    history.pop(removed, None)
    last = record.get('last_success') or {}
    if last.get('destination') != removed:
        return
    # Prefer a known receipt for the same plan and media. A repair or legacy
    # take can predate per-take records. Never copy a deleted take's seed/model.
    candidates = ['renders/'+item['name'] for item in remaining]
    known = [history[p] for p in candidates if p in history]
    fallback = {key:last[key] for key in ('fingerprint','media_sizes','image_overrides') if key in last}
    fallback.update(destination=candidates[0], inferred=True)
    match = next((s for s in known if s.get('fingerprint') == last.get('fingerprint')
                  and s.get('media_sizes',{}) == last.get('media_sizes',{})
                  and s.get('image_overrides',{}) == last.get('image_overrides',{})), None)
    receipt = match or history.get(candidates[0], fallback)
    record['last_success'] = receipt
    history.pop(receipt['destination'], None)
    record['status'] = 'complete'


def settings_name(name):
    # Bounded even for long Unicode file names. Never use request paths as keys.
    return 'take-' + hashlib.sha256(name.encode('utf-8')).hexdigest() + '.json'


def save_settings(root, ctx, context):
    """One immutable input snapshot per render, independent of mutable drafts."""
    from select_images import preview
    settings, plan = context['settings'], context['plan']
    name = context['mv_file'].name
    keys = ('mode','shape','width','height','fit','audio_mode','source_audio','start','end',
            'seconds','voice','pre_frames','post_frames','frames','generation_frames',
            'guide_reserve','guide_memory','reference','method')
    data = {key:plan[key] for key in keys if key in plan}
    data.update({k:settings[k] for k in ('model','seed','prompt','effective_prompt','pass2_seed',
                                         'steps','sampler','cfg','created_utc') if k in settings})
    data.update(project_id=ctx['project_id'], cut=ctx['cut_id'], destination=name,
                images=ctx['images'], video_bytes=context['mv_file'].stat().st_size,
                previews={role:preview(context['directory']/(role+'.png'),256)
                          for role in ('start','end','reference') if role in ctx['images'] or role in plan})
    write_record(checked(root, 'progress', settings_name(name)), data)


def locate(app, request):
    folder, cut, token = request['folder'], request['cut'], request['token']
    root, plan = app.project(folder)
    if root != app.drive_root.resolve()/folder or root.resolve() != root:
        raise ValueError(STALE)
    reader = app.render_reader
    path = reader.paths.get(token) if reader.scope == (app.drive_root, folder) else None
    if path is None:
        recent = reader.recent.get(token)
        if recent and recent[:2] == (app.drive_root, folder):
            path = recent[2]
    if not cut or not path or path != checked(root, 'renders', path.name):
        raise ValueError(STALE)
    groups, _ = catalogue(root, plan)
    takes = next((g['takes'] for g in groups if g['id']==cut), [])
    chosen = next((t for t in takes if t['name']==path.name), None)
    if not chosen or not chosen['take'] or not chosen.get('revision'):
        raise ValueError(STALE)
    return root, plan, path, takes, chosen


def take_settings(app, request):
    root, plan, path, _, chosen = locate(app, request)
    cut, name = request['cut'], path.name
    if request.get('revision') and request['revision'] != chosen['revision']:
        raise ValueError(STALE)
    size = int(chosen['revision'].split(':')[0])
    info = repair_info(root, plan['project_id'], cut, name)
    if info:
        if info.get('video_bytes', size) != size:
            return {}
        return dict(info, repair=True)
    data = optional_progress(root, settings_name(name))
    if data:
        if (data.get('project_id'), data.get('cut'), data.get('destination'), data.get('video_bytes')) != (
                plan['project_id'], cut, name, size):
            return {}
        return data
    # Older releases kept a partial receipt. Do not substitute current project inputs.
    record = optional_progress(root, cut+'.json')
    dest = 'renders/'+name
    row = record.get('last_success') or {}
    if row.get('destination') != dest:
        row = (record.get('previous_takes') or {}).get(dest) or {}
    if row.get('inferred') or row.get('destination') != dest or row.get('video_bytes',size) != size:
        return {}
    return dict(row.get('frame_plan') or {}, **{k:row[k] for k in
                ('images','reference','method','model','seed') if k in row})


def snapshot(app, request):
    root, plan, path, takes, chosen = locate(app, request)
    cut = request['cut']
    if chosen['revision'] != request.get('revision'):
        raise ValueError(STALE)
    remaining = [t for t in takes if t is not chosen and t['take'] and t.get('revision')
                 and int(t['revision'].split(':')[0]) > 0]
    if not remaining:
        raise ValueError(LAST)
    # Only exact siblings in the managed output directories. Never search backups.
    files = {'renders':path}
    settings = checked(root, 'progress', settings_name(path.name))
    if settings.is_file():
        files['settings'] = settings
    if repair_info(root, plan['project_id'], cut, path.name):
        files['settings'] = checked(root, 'progress', path.stem.rsplit('_FIX_',1)[0]+'.repair.json')
    for quality in OUTPUTS:
        target, legacy = upscale_paths(root, quality, path.name)
        if target.exists():
            files[quality] = target
        if legacy and legacy.exists():
            files[quality+'_legacy' if quality in files else quality] = legacy
    from select_thumbnails import cached, location
    if cached(path, chosen['revision']):
        files['thumbnail'] = location(path)
    stamps = {}
    for label, item in files.items():
        if not item.is_file():
            raise ValueError(STALE)
        st = item.stat()
        stamps[label] = (item, st.st_size, st.st_mtime_ns)
    key = (plan['project_id'], cut, stamps, [(t['name'], t.get('revision')) for t in takes])
    return key, files, chosen, remaining


def remove(cut, files, chosen, remaining):
    root = files['renders'].parent.parent
    numbers(root, {cut:max(chosen['take'],remaining[0]['take'])})
    progress = checked(root, 'progress', cut+'.json')
    record = load_json(progress) if progress.exists() else None
    if record is not None:
        remaining_record(record, 'renders/'+chosen['name'], remaining)
    # Stage by renaming within each directory. Until metadata is committed,
    # a failed operation can restore all the originals without copying MP4s.
    moved = []
    try:
        for path in files.values():
            temp = path.with_name('.'+secrets.token_hex(16)+'.deleting')
            if temp.exists() or temp.is_symlink() or path.is_symlink() or path.resolve()!=path:
                raise ValueError(STALE)
            path.rename(temp)
            moved.append((path, temp))
        if record is not None:
            write_record(progress, record)
    except Exception:
        for path, temp in reversed(moved):
            if not path.exists() and not path.is_symlink():
                temp.rename(path)
        raise
    failed = []
    for _, temp in moved:
        try:
            temp.unlink()
        except OSError:
            failed.append(temp.name)
    return failed


class TakeManagement:
    deletion = None

    def dispatch(self, action, values=None):
        if action == 'mv_stills':
            from select_images import stills
            return stills(self, values)
        if action == 'mv_take_settings':
            return take_settings(self, values)
        if action == 'mv_cuts':
            with self.lock:
                data = super().dispatch(action, values)
                root, plan = self.project(values['folder'])
                if (root,plan['project_id']) != getattr(self, '_observed_takes', None):
                    observe(root, plan)
                    self._observed_takes = root,plan['project_id']
                return data
        if action not in ('mv_take_check','mv_take_delete'):
            return super().dispatch(action, values)
        with self.lock:
            if (not self.ready or self.state['busy'] or self.pending_save or self.repair_pending
                    or self.state['phase']=='finished'):
                raise RuntimeError('処理と保存の完了を待ってください / Wait for jobs and saves')
            previous, self.deletion = self.deletion, None
            if action == 'mv_take_check':
                key, files, chosen, others = snapshot(self, values)
                ticket = secrets.token_hex(16)
                self.deletion = (ticket, time.monotonic(), dict(values), key)
                return dict(ticket=ticket, cut=values['cut'], name=chosen['name'], take=chosen['take'],
                            latest=others[0]['take'], files=list(files))
            if (not previous or previous[0] != values.get('ticket')
                    or time.monotonic()-previous[1] > 180):
                raise ValueError(STALE)
            req = previous[2]
            key, files, chosen, others = snapshot(self, req)
            if key != previous[3]:
                raise ValueError(STALE)
            failed = remove(req['cut'], files, chosen, others)
            self.render_reader.paths.pop(req['token'], None)
            self.render_reader.recent.pop(req['token'], None)
            return dict(latest=others[0]['name'], cleanup_failed=failed)
