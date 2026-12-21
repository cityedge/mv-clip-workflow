"""Project guide selection, independent of the soundtrack and model choices."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import wave

from mv_contract import inside, load_json
from mv_runtime import atomic_json
from select_policy import stamp
from vocal_worker import MODEL, SIZE, SHA256

STALE = '分離ボーカルが未作成か原曲が変更されています。ボーカルを分離してください / Separate vocals for the current song'
FORMAT = 'mv-vocals/1'


def master(root, plan):
    for asset in plan['assets']:
        if asset['id']==plan['audio_id'] and asset['kind']=='audio' and asset.get('path'):
            return inside(root,asset['path'])
    return None


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):
            h.update(block)
    return h.hexdigest()


def choice(value,inherit=True):
    if value not in (('mix','vocals','inherit','unguided') if inherit else ('mix','vocals')):
        raise ValueError('歌唱ガイドを確認してください / Invalid vocal guide')
    return value


def default(root,plan):
    path = inside(root,'progress/voice.default.json')
    if path.is_file():
        item = load_json(path)
        if item.get('project_id')==plan['project_id']:
            return choice(item.get('voice'),False)
    return 'mix'


class VocalMixin:
    local_libraries = None
    _verified_voice = None

    def vocal_model(self):
        return self.drive_root/'models/demucs'/MODEL

    def voice_state(self,root,plan):
        source = master(root,plan)
        model = self.vocal_model()
        state = dict(default=default(root,plan),model=model.is_file() and model.stat().st_size==SIZE,
                     model_path=str(model),status='missing',song=source.name if source else '')
        if not source or not source.is_file():
            return dict(state,status='no_audio')
        try:
            path = inside(root,'stems/vocals.wav')
            meta = inside(root,'stems/vocals.json')
            if not path.is_file() and not meta.is_file():
                return state
            state['status']='stale'
            key = (plan['project_id'],stamp(source),stamp(meta),stamp(path))
            if key!=self._verified_voice:
                record = load_json(meta)
                if (not isinstance(record,dict) or record.get('format')!=FORMAT
                    or record.get('project_id')!=plan['project_id'] or record.get('model')!=SHA256
                    or record.get('source')!=digest(source) or record.get('vocals')!=digest(path)):
                    return state
                self._verified_voice=key
            state['status']='ready'
        except (ValueError,OSError):
            state['status']='stale'
        return state

    def scene(self,folder,cut_id,*,reset_draft=False):
        v=super().scene(folder,cut_id,reset_draft=reset_draft)
        v['voice_default']=default(*self.project(folder))
        v['voice']=choice(v.get('voice','inherit')) if v['audio_mode']=='file' else 'inherit'
        return v

    def dispatch(self,action,values=None):
        if action not in ('voice_default','split_vocals','mv_cuts','preview','mv_draft','mv_generate'):
            return super().dispatch(action,values)
        v=dict(values or {})
        with self.lock:
            if action=='mv_cuts':
                result=super().dispatch(action,v)
                return dict(result,voice_state=self.voice_state(*self.project(v['folder'])))
            if action in ('voice_default','split_vocals'):
                if not self.ready or self.state['busy'] or self.pending_save or self.repair_pending:
                    raise RuntimeError('処理完了後に実行 / Wait until idle')
                root,plan=self.project(v['folder'])
                info=self.voice_state(root,plan)
                if action=='voice_default':
                    new=choice(v['voice'],False)
                    if new=='vocals' and info['status']!='ready':
                        raise ValueError(STALE)
                    atomic_json(inside(root,'progress/voice.default.json'),dict(project_id=plan['project_id'],voice=new))
                    return dict(info,default=new)
                if info['status']=='no_audio':
                    raise ValueError('原曲がありません / Missing song')
                if not info['model']:
                    raise ValueError('モデルを配置してください / Model required: '+str(self.vocal_model()))
                if info['status']=='ready':
                    return {'cached':True}
                self.cancel.clear()
                self.elapsed_offset=0
                self.state.update(busy=True,operation='split_vocals',phase='preparing',error='',result=None,
                                  started=time.monotonic(),elapsed_seconds=None,frame_plan=None,workspace_job=None,
                                  performance=None,last_seed=None,
                                  message='音源を準備中 / Preparing audio')
                try:
                    self.pool.submit(self.separate_vocals,root,plan)
                except BaseException:
                    self.state['busy']=False
                    raise
                return {'ok':True}
            v.pop('_vocal_path',None)
            v.pop('_vocal_stamp',None)
            selected=choice(v.get('voice','inherit'))
            expected=v.pop('voice_default',None)
            if action!='mv_draft' and v.get('mv_context') and v.get('audio_mode')=='file':
                root,plan=self.project(v['mv_context']['folder'])
                if selected=='inherit':
                    selected=default(root,plan)
                    if expected is not None and expected!=selected:
                        raise ValueError('歌唱の作品標準が変わりました。一覧を更新 / Refresh the changed default')
                if selected=='vocals':
                    if self.voice_state(root,plan)['status']!='ready':
                        raise ValueError(STALE)
                    song=master(root,plan)
                    if str(song)!=v.get('audio'):
                        raise ValueError('原曲を再読み込み / Reload the song')
                    vocal=inside(root,'stems/vocals.wav')
                    v['_vocal_path']=str(vocal)
                    v['_vocal_stamp']=(stamp(song),stamp(vocal))
            return super().dispatch(action,v)

    def vocal_python(self):
        return self.venv/'bin/python'

    def vocal_process(self,args,log,limit,progress=False):
        env=dict(os.environ,CUDA_VISIBLE_DEVICES='',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
        if self.local_libraries:
            env['PYTHONPATH']=str(self.local_libraries)
        with log.open('wb') as out,subprocess.Popen(args,stdout=out,stderr=out,env=env,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            start=time.monotonic()
            try:
                while proc.poll() is None:
                    self.check_cancel()
                    if time.monotonic()-start>limit:
                        raise TimeoutError('ボーカル分離の時間切れ / Separation timed out')
                    if progress:
                        with log.open('rb') as f:
                            f.seek(max(0,log.stat().st_size-2048))
                            pct=re.findall(rb'(\d+)%\|',f.read())
                        if pct:
                            self.update(message='ボーカル分離中 / Separating vocals · '+pct[-1].decode()+'%')
                    self.cancel.wait(.4)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        self.check_cancel()
        if proc.returncode:
            detail=log.read_text('utf-8',errors='replace').strip().splitlines()
            raise RuntimeError('音源・Demucsの準備を確認 / Check audio and Demucs: '+(detail[-1][-400:] if detail else str(proc.returncode)))

    def prepare_demucs(self,log):
        # Install only on explicit use. The Colab private environment shares
        # the exact PyTorch build already used for LTX.
        marker=self.venv/'demucs-4.0.1.ready'
        if not marker.exists():
            self.update(message='Demucsの初回準備 / Installing Demucs')
            self.vocal_process([self.vocal_python(),'-m','pip','install','--disable-pip-version-check',
                '-q','--constraint',self.root/'constraints.txt','demucs==4.0.1'],log,480)
            marker.touch()

    def separate_vocals(self,root,plan):
        phase,error='error',''
        message='分離に失敗 / Separation failed'
        try:
            song=master(root,plan)
            source_key=stamp(song)
            folder=inside(root,'stems')
            folder.mkdir(exist_ok=True)
            dest,meta=folder/'vocals.wav',folder/'vocals.json'
            if dest.is_symlink() or meta.is_symlink():
                raise ValueError('Invalid stems path')
            if dest.exists() or meta.exists():
                old=load_json(meta) if meta.is_file() else {}
                if (not isinstance(old,dict) or old.get('format')!=FORMAT or
                    old.get('project_id')!=plan['project_id'] or (dest.is_file() and digest(dest)!=old.get('vocals'))):
                    raise ValueError('既存の stems/vocals.* を退避してください / Move existing unrelated stems first')
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                tmp=Path(tmp)
                pcm=tmp/'master.wav'
                stem=tmp/'vocals.wav'
                log=tmp/'demucs.log'
                self.check_cancel()
                self.vocal_process(['ffmpeg','-nostdin','-v','error','-i',song,'-map','0:a:0','-vn',
                                    '-ar','48000','-ac','2','-c:a','pcm_s16le',pcm],log,300)
                self.prepare_demucs(log)
                self.update(phase='separating',message='ボーカル分離中 / Separating vocals')
                self.vocal_process([self.vocal_python(),'-X','utf8',Path(__file__).with_name('vocal_worker.py'),
                                    self.vocal_model(),pcm,stem],log,3600,True)
                with wave.open(str(pcm)) as a,wave.open(str(stem)) as b:
                    if not a.getnframes() or a.getparams()!=b.getparams():
                        raise ValueError('ボーカルと原曲の長さが異なります / Vocal timing mismatch')
                    samples=a.getnframes()
                info=dict(format=FORMAT,project_id=plan['project_id'],model=SHA256,
                          source=digest(song),vocals=digest(stem),samples=samples,sample_rate=48000)
                self.update(phase='saving',message='分離ボーカルを保存中 / Saving vocals')
                with tempfile.TemporaryDirectory(dir=folder) as stage:
                    stage=Path(stage)
                    shutil.copyfile(stem,stage/dest.name)
                    atomic_json(stage/meta.name,info)
                    self.check_cancel()
                    if source_key!=stamp(song):
                        raise ValueError('原曲が変更されました / Song changed')
                    # Keep the last verified pair on a failed Drive write.
                    if dest.exists():
                        shutil.copyfile(dest,stage/'previous.wav')
                    (stage/dest.name).replace(dest)
                    try:
                        (stage/meta.name).replace(meta)
                    except OSError:
                        if (stage/'previous.wav').exists():
                            (stage/'previous.wav').replace(dest)
                        else:
                            dest.unlink()
                        raise
            phase,message='complete','分離完了。歌唱ガイドを選べます / Vocals ready. Choose a guide'
        except InterruptedError:
            phase,message='cancelled','中止しました / Cancelled'
        except Exception as exc:
            error=str(exc)
        finally:
            self.update(busy=False,phase=phase,error=error,message=message,elapsed_seconds=self.operation_elapsed())
