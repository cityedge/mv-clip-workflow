"""Project navigation only. Reuses the existing Colab engine and manual form."""
import hashlib
import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
import ltx25_runtime
from ltx25_runtime import ColabApp, MANIFEST
from mv_contract import load_json, validate, inside, leaf
from mv_preview import RenderReader, take_prefix


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(path)


def fingerprint(p, c):
    ids={c['start_image'],c['end_image'],p['audio_id'] if c['audio_mode']=='file' else None}
    assets=[a for a in p['assets'] if a['id'] in ids]
    return hashlib.sha256(json.dumps([p['project_id'],p['shape'],assets,c],sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def save_flat_video(directory, video, cut_id, model):
    """Prefix the take number so the editor can still read the time range at the end."""
    directory.mkdir(parents=True, exist_ok=True)
    # Older builds used the first 24 characters and no model tag. Keep those
    # takes in the sequence even if the title, time range or engine changes.
    prefix = take_prefix(cut_id)
    pattern = re.compile(rf'(?:{re.escape(prefix)}|{re.escape(cut_id[:24])})_T([0-9]+)_.+\.mp4', re.I)
    take = 1 + max((int(m[1]) for p in directory.iterdir() if (m := pattern.fullmatch(p.name))), default=0)
    while True:
        filename = video.name.removeprefix(model + '_')
        target = directory / f'{prefix}_T{take:02d}_{model}_{filename}'
        partial = target.with_suffix('.mp4.partial')
        take += 1
        if target.exists():
            continue
        try:
            writer = partial.open('xb')
        except FileExistsError:
            continue
        try:
            with writer:
                if target.exists():
                    continue
                with video.open('rb') as reader:
                    shutil.copyfileobj(reader, writer, length=512 * 1024)
            partial.replace(target)
            return target
        finally:
            partial.unlink(missing_ok=True)


class MVColabApp(ColabApp):
    model_tag = MANIFEST.get('model', 'LTX25')
    supports_full8 = True

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.render_reader=RenderReader()
        self._idle_reader = None
        self._idle_memory = None

    def _sample_idle_memory(self):
        try:
            # Use the same platform-specific probe as a job, without starting a recorder.
            values = ltx25_runtime.PerformanceRecorder().probe()
            self._idle_memory = (time.monotonic(), values)
        except Exception:
            self._idle_memory = None

    def current_memory(self):
        # Called under the status lock. Never run nvidia-smi on the callback thread.
        recorder = self.recorder
        if recorder is not None:
            latest = recorder.latest
            self._idle_memory = latest
        else:
            latest = self._idle_memory
            if (self.state['phase'] != 'finished'
                    and not (self._idle_reader and self._idle_reader.is_alive())
                    and (not latest or time.monotonic() - latest[0] >= 1)):
                self._idle_reader = threading.Thread(target=self._sample_idle_memory, daemon=True,
                                                     name='mv-idle-memory')
                try:
                    self._idle_reader.start()
                except RuntimeError:
                    self._idle_reader = None
        return latest[1] if latest and time.monotonic() - latest[0] <= 6 else None

    @staticmethod
    def check_method(value, *, allow_inherit=False):
        if value in ('8plus3','full8') or (allow_inherit and value=='inherit'):
            return value
        raise ValueError('生成方式が不正です / Invalid generation method')

    def project_method(self, root, plan):
        path=inside(root,'progress/method.default.json')
        if path.is_file():
            saved=load_json(path)
            if saved.get('project_id')==plan['project_id']:
                return self.check_method(saved.get('method'))
        return '8plus3'

    def resolve_method(self, values, default):
        choice=self.check_method(values.get('method','inherit'),allow_inherit=True)
        if choice!='inherit':
            return choice
        if values.get('method_default',default)!=default:
            raise ValueError('標準の生成方式が変わりました。一覧を更新してください / Default method changed. Refresh the list.')
        return default

    def project(self, folder):
        if not leaf(folder) or folder.lower() in ('models','output'):
            raise ValueError('Invalid MV folder')
        root = inside(self.drive_root,folder)
        return root, validate(load_json(root / 'project.json'),True)

    def listing(self, folder):
        root,p = self.project(folder)
        available = {}
        changed = {}
        for a in p['assets']:
            if a['path']:
                path = inside(root,a['path'])
                size = path.stat().st_size if path.is_file() else 0
                if size > 0:
                    available[a['id']] = str(path)
                    if size != a['bytes']:
                        changed[a['id']] = size
        cuts=[]
        for c in p['cuts']:
            required=[c['start_image']] + ([c['end_image']] if c['end_image'] else []) + ([p['audio_id']] if c['audio_mode']=='file' else [])
            progress = root/'progress'/(c['id']+'.json')
            record = load_json(progress) if progress.is_file() else {}
            last = record.get('last_success') or {}
            destination=last.get('destination','')
            saved=inside(root,destination) if destination else None
            # Keep drafts keyed to the original plan. Only the render depends on
            # replaced media. Legacy successes used the sizes in project.json.
            sizes={key:changed[key] for key in required if key in changed}
            ready=all(key in available for key in required)
            same_plan=last.get('fingerprint') == fingerprint(p,c)
            previous=last.get('media_sizes',{}) if same_plan else {}
            done = ready and same_plan and previous==sizes and saved is not None and (
                (saved.suffix.lower()=='.mp4' and saved.is_file()) or
                (saved.is_dir() and any(saved.glob('*.mp4'))))
            cuts.append({**c,'ready':ready,'completed':done,'media_sizes':sizes,
                         'media_changed':ready and previous!=sizes,
                         'last_output':str(saved) if done else '',
                         'status':record.get('status','pending')})
        return root,p,available,cuts

    def scene(self, folder, cut_id, *, reset_draft=False):
        root,p,available,cuts=self.listing(folder)
        c=next((x for x in cuts if x['id']==cut_id),None)
        if c is None or not c['ready']:
            raise ValueError('素材が不足しています / Cut is not ready')
        original=next(x for x in p['cuts'] if x['id']==cut_id)
        context={'folder':folder,'project_id':p['project_id'],'cut_id':cut_id,'fingerprint':fingerprint(p,original),
                 'media_sizes':c['media_sizes'],'planned':original}
        v={'method':'inherit','method_default':self.project_method(root,p),
           'mode':c['mode'],'audio_mode':c['audio_mode'],'image':available[c['start_image']],
           'end_image':available.get(c['end_image'],''),'audio':available.get(p['audio_id'],'') if c['audio_mode']=='file' else '',
           'start':c['start'] or 0,'end':c['end'] or c['seconds'],'seconds':c['seconds'],
           'shape':p['shape'],'fit':'crop','prompt':c['prompt'],'seed':-1,'title':c['id'],
           'auto_name':c['kind']=='main' and c['audio_mode']=='file','long_mode':c['seconds']>12,'mv_context':context}
        draft=root/'progress'/(cut_id+'.draft.json')
        if c['mode'] == 'flf2v':
            v['guide_memory'] = True
        if reset_draft:
            # A normal fresh cut inherits the form's tile setting. A reset must
            # restore the initial unchecked value, including on later visits.
            v['tiled'] = False
            atomic_json(draft, {'fingerprint':context['fingerprint'], 'values':{'tiled':False}})
        elif draft.is_file():
            saved=load_json(draft)
            if saved.get('fingerprint')==context['fingerprint']:
                # Restore edits except machine-local/Drive paths. Planned paths are resolved afresh.
                edits = saved.get('values', {})
                # Older forms auto-saved 8+3 on navigation. Only Full 8 was opt-in.
                legacy='full8' if edits.get('method')=='full8' else 'inherit'
                v['method']=self.check_method(edits.get('method_choice',legacy),allow_inherit=True)
                for k in ('prompt','seed','start','end','seconds','shape','fit','title','auto_name','long_mode','tiled'):
                    if k in edits: v[k]=edits[k]
                # Older I2V drafts contain the generator's effective false even though
                # the checkbox was hidden. Only restore an applicable FLF2V preference.
                if c['mode'] == 'flf2v' and edits.get('mode', c['mode']) == 'flf2v':
                    if isinstance(edits.get('guide_memory'), bool):
                        v['guide_memory'] = edits['guide_memory']
        return v

    def dispatch(self, action, values=None):
        values=values or {}
        if action=='render_preview':
            return self.render_reader.dispatch(self,values)
        with self.lock:
            if action == 'mv_generate':
                ctx = values.get('mv_context') or {}
                scene = self.scene(ctx.get('folder'), ctx.get('cut_id')) if ctx else None
                if not scene or scene['mv_context']['fingerprint'] != ctx.get('fingerprint'):
                    raise ValueError('カットを適用してください / Apply a cut first')
                method=self.resolve_method(values,scene['method_default'])
                result = super().dispatch('generate',{**values,'method':method,'mv_context':scene['mv_context']})
                self.state['mv_cut_id'] = ctx['cut_id']
                return result
            if action == 'generate':
                ordinary = dict(values)
                ctx=ordinary.pop('mv_context',None) or {}
                folder=ctx.get('folder') or values.get('method_folder')
                default=self.project_method(*self.project(folder)) if folder else '8plus3'
                ordinary['method']=self.resolve_method(values,default)
                result = super().dispatch(action,ordinary)
                self.state.pop('mv_cut_id',None)
                return result
            if action.startswith('mv_'):
                if self.state['busy'] or self.pending_save:
                    raise RuntimeError('処理・保存の完了を待ってください / Wait for processing and saving')
                if action=='mv_projects':
                    result=[]
                    for d in sorted(self.drive_root.iterdir()):
                        if d.is_dir() and (d/'project.json').is_file():
                            try:
                                _,p=self.project(d.name);result.append({'folder':d.name,'title':p['title']})
                            except (ValueError,OSError,TypeError,KeyError):
                                result.append({'folder':d.name,'title':d.name,'error':'Invalid project.json'})
                    return result
                if action=='mv_cuts':
                    root,p,_,cuts=self.listing(values['folder'])
                    return {'title':p['title'],'cuts':cuts,'method_default':self.project_method(root,p)}
                if action=='mv_method_default':
                    root,p=self.project(values['folder'])
                    method=self.check_method(values['method'])
                    atomic_json(inside(root,'progress/method.default.json'),
                                {'project_id':p['project_id'],'method':method})
                    return method
                if action=='mv_scene': return self.scene(values['folder'],values['cut_id'])
                if action=='mv_reset_scene':
                    return self.scene(values['folder'],values['cut_id'],reset_draft=True)
                if action=='mv_draft':
                    ctx=values['mv_context'];root,p=self.project(ctx['folder'])
                    if ctx.get('project_id')!=p['project_id'] or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',ctx.get('cut_id','')) or not re.fullmatch(r'[a-f0-9]{64}',ctx.get('fingerprint','')):
                        raise ValueError('Invalid draft identity')
                    # Preserve an old-plan draft without applying it to the new plan.
                    # Missing/replaced inputs must not trap the user in the current cut.
                    draft={k:v for k,v in values.items() if k not in ('mv_context','method_default','method_folder','method')}
                    path=inside(root,'progress/'+ctx['cut_id']+'.draft.json')
                    # Fixed-model forms do not expose #05's engine override. Keep it
                    # only for the same cut revision, never across a plan change.
                    if 'engine' not in draft and path.is_file():
                        saved=load_json(path)
                        engine=saved.get('values',{}).get('engine')
                        if saved.get('fingerprint')==ctx['fingerprint'] and engine in ('LTX23','LTX25'):
                            draft['engine']=engine
                    choice=self.check_method(values.get('method','inherit'),allow_inherit=True)
                    draft['method_choice']=choice
                    if choice!='inherit':
                        draft['method']=choice  # Explicit modes remain readable by older notebooks.
                    if draft.get('mode') != 'flf2v':
                        draft.pop('guide_memory', None)
                    if len(json.dumps(draft))>64000: raise ValueError('Draft too large')
                    atomic_json(path,{'fingerprint':ctx['fingerprint'],'values':draft})
                    return {'saved':True}
                raise ValueError('Unknown MV action')
            if action == 'preview' and values.get('mv_context'):
                ctx=values['mv_context'];scene=self.scene(ctx['folder'],ctx['cut_id'])
                if scene['mv_context']['fingerprint']!=ctx['fingerprint']: raise ValueError('企画が更新されています / Reload the project')
                values={**values,'mv_context':scene['mv_context']}
            result = super().dispatch(action,values)
            if action == 'status' and values.get('memory'):
                result['current_memory'] = self.current_memory()
            if action in ('preview','restart','finish'):
                self.state.pop('mv_cut_id',None)
            return result

    def record(self, ctx, status, destination=None):
        root,_=self.project(ctx['folder'])
        path=root/'progress'/(ctx['cut_id']+'.json')
        old=load_json(path) if path.exists() else {}
        record={**old,'status':status,'attempt':ctx['attempt'],'fingerprint':ctx['fingerprint'],
                'model':self.model_tag,'method':ctx.get('method','8plus3')}
        if status=='complete':
            record['last_success']={'fingerprint':ctx['fingerprint'],'destination':destination,
                                    'media_sizes':ctx.get('media_sizes',{}),
                                    'attempt':ctx['attempt'],'model':self.model_tag,'method':record['method']}
        atomic_json(path,record)

    def work(self, action, values):
        ctx=values.get('mv_context') if action=='generate' else None
        self.mv_active=None
        if ctx:
            ctx={**ctx,'attempt':uuid.uuid4().hex,'method':values.get('method','8plus3')}
            try:
                self.record(ctx,'running')
                self.mv_active=ctx
            except Exception as exc:
                self.update(busy=False,phase='error',error=str(exc));return
        try:
            super().work(action,values)
            if ctx and self.state['phase'] in ('error','cancelled'):
                self.record(ctx,self.state['phase'])
        except Exception as exc:
            self.update(busy=False,phase='error',error=str(exc))
        finally:
            self.mv_active=None

    def publish_result(self, context):
        if not (context.get('mv_context') or getattr(self,'mv_active',None)):
            return super().publish_result(context)
        self.update(result={'id':context['id'],'kind':'video','plan':context['plan'],
                            'seed':context['seed'],'drive':str(context.get('mv_file','')),
                            'saved':context['saved'],'video_saved':context['video_saved'],
                            'mv_clip':True,'files':self.result_files()})

    def finish_outputs(self, context):
        ctx=context.get('mv_context') or getattr(self,'mv_active',None)
        if not ctx:
            return super().finish_outputs(context)
        context['mv_context']=ctx
        self.update(phase='saving',error='',message='MVクリップを保存中 / Saving MV clip')
        try:
            root,p=self.project(ctx['folder'])
            if p['project_id']!=ctx['project_id']:
                raise ValueError('作品フォルダーが入れ替わっています / Project folder changed')
            if not context['video_saved']:
                context['mv_file']=save_flat_video(inside(root,'renders'),context['video'],ctx['cut_id'],self.model_tag)
                context['video_saved']=True
            self.record(ctx,'complete',context['mv_file'].relative_to(root).as_posix())
            context['saved']=True
            self.pending_save=None
            self.update(phase='complete',message='MVクリップを保存しました / MV clip saved')
        except Exception as exc:
            self.pending_save=context
            self.update(phase='save_failed',error=str(exc),message='保存を再試行してください / Retry saving')
        self.publish_result(context)
