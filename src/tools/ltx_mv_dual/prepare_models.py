"""CPU #10. Only manifest entries can be queued, never paths or URLs from the UI."""
import hashlib
import http.client
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import uuid

BLOCK = 4 * 1024**2


class StopQueue(Exception):
    pass


class ModelIssue(Exception):
    pass


class Preparation:
    def __init__(self, models, specs, flush):
        self.models, self.files, self.flush = models, specs, flush
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.panel = ''
        self.started = 0
        self.s = dict(busy=False, phase='idle', states=['checking']*len(specs), queue=[],
                      active=None, done=0, attempt=1, saved=0, errors={}, auth=None, stopping=False)

    def update(self, **changes):
        with self.lock:
            self.s.update(changes)

    def snapshot(self):
        with self.lock:
            elapsed = time.monotonic()-self.started if self.s['busy'] else 0
            return dict(self.s, states=list(self.s['states']), errors=dict(self.s['errors']), elapsed=elapsed)

    def dispatch(self, action, args=None):
        with self.lock:
            if action == 'state':
                return self.snapshot()
            if action == 'stop' and self.s['busy'] and self.s['queue']:
                self.stop.set()
                self.update(stopping=True)
                return self.snapshot()
            if self.s['busy'] or self.s['phase']=='finished':
                raise ValueError('busy')
            if action not in ('refresh', 'download', 'finish'):
                raise ValueError('invalid')
            queue = []
            if action == 'download':
                args = args or {}
                ids = args.get('ids')
                if not isinstance(ids, list) or not ids or len(ids)>len(self.files) or any(
                    type(i) is not int or not 0<=i<len(self.files) for i in ids):
                    raise ValueError('invalid')
                required = {i for i,spec in enumerate(self.files)
                            if spec['required'] and self.s['states'][i]=='missing'}
                queue = sorted(set(ids) | required)
                if any(self.s['states'][i]!='missing' for i in queue):
                    raise ValueError('refresh')
                if any(self.files[i]['gated'] for i in queue) and args.get('accepted') is not True:
                    raise ValueError('license')
            self.stop.clear()
            self.started = time.monotonic()
            self.update(busy=True, phase='flush' if action=='finish' else 'scan', queue=queue,
                        active=None, done=0, attempt=1, saved=0, errors={}, auth=None, stopping=False)
            self.thread = threading.Thread(target=self.run, args=(action,queue), daemon=True)
            self.thread.start()
            return self.snapshot()

    def path(self, i):
        item = self.files[i]
        path = self.models/item['folder']/item['name']
        if path.is_symlink() or not path.resolve().is_relative_to(self.models):
            raise ValueError('unsafe')
        return path

    def check(self, i):
        item = self.files[i]
        try:
            path = self.path(i)
            if not path.exists():
                return 'missing'
            if not path.is_file() or path.stat().st_size != item['bytes']:
                return 'mismatch'
            # Match #11's lightweight checks. Verify small executable assets before reuse.
            if item['bytes'] <= 8*1024**2 and item.get('sha256'):
                if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:
                    return 'mismatch'
            return 'ok'
        except (OSError, ValueError):
            return 'unreadable'

    def scan(self):
        if not self.models.is_dir():
            raise OSError('Drive unavailable')
        self.update(states=[self.check(i) for i in range(len(self.files))])

    def failed(self, ids, reason):
        with self.lock:
            for i in ids:
                if self.s['states'][i]!='ok':
                    self.s['errors'][str(i)] = reason

    def completed(self, i):
        with self.lock:
            self.s['states'][i]='ok'
            self.s['saved']+=1

    def run(self, action, queue):
        phase='idle'
        try:
            if action=='finish':
                self.flush()
                phase='finished'
            else:
                self.scan()
                if action=='download':
                    self.download(queue)
                    phase='stopped' if self.stop.is_set() else 'done'
        except StopQueue:
            phase='stopped'
        except Exception:
            phase='flushError' if action=='finish' else 'driveError'
        finally:
            self.update(busy=False, phase=phase, active=None, done=0, auth=None, stopping=False)

    def download(self, queue):
        pending = [i for i in queue if self.s['states'][i]=='missing']
        gated = [i for i in pending if self.files[i]['gated']]
        if gated and not self.stop.is_set():
            self.gated(gated)
        for i in pending:
            if self.stop.is_set():
                break
            if self.files[i]['gated']:
                continue
            self.update(active=i, done=0, phase='fetch', attempt=1)
            try:
                self.public(i)
                self.completed(i)
            except ModelIssue as exc:
                self.failed([i],str(exc))
                if str(exc)=='space':
                    break
            except (OSError,ValueError):
                self.failed([i],'write')
                break
        self.update(phase='scan', active=None)
        self.scan()
        if not self.stop.is_set():
            for i in queue:
                if self.s['states'][i]!='ok' and str(i) not in self.s['errors']:
                    self.failed([i],'incomplete')

    def gated_progress(self, i, event):
        # The SDK can report interleaved transfer and file reconstruction counters.
        # Only the file-sized counter represents the bytes going into this model.
        with self.lock:
            kind, expected = event['kind'], self.files[i]['bytes']
            if kind=='download':
                if self.s['active']!=i:
                    self.update(active=i, phase='fetch', done=0)
                return
            if self.s['active']!=i or self.s['phase']=='sync':
                return
            copying = kind=='copy_progress'
            if not copying and (self.s['phase']!='fetch' or event.get('total') not in (None,0,expected)):
                return
            if copying and self.s['phase']=='fetch':
                self.update(phase='copy', done=0)
            done = min(expected, max(self.s['done'], int(event['done'])))
            self.update(done=done)
            if copying and done==expected:
                self.update(phase='sync')

    def gated(self, ids):
        """One isolated browser login for only the missing LTX 2.5 base weights."""
        mapping={self.files[i]['name']:i for i in ids}
        failure='sdkError'
        auth={}
        self.update(phase='sdk', active=None)

        def handle(event):
            nonlocal failure
            kind=event['kind']
            if kind in ('auth_url','auth_code'):
                if kind=='auth_url':
                    url=event['url']
                    p=urlsplit(url)
                    if p.scheme!='https' or p.netloc not in ('huggingface.co','hf.co'):
                        raise ValueError('auth')
                    auth['url']=url
                elif re.fullmatch('[A-Za-z0-9-]{3,40}',event['code']):
                    auth['code']=event['code']
                self.update(phase='auth', auth=dict(auth))
            elif kind=='authorized':
                self.update(phase='access',auth=None)
                failure='accessError'
            elif kind=='access_granted':
                failure='gatedError'
            elif kind in ('download','progress','copy_progress'):
                self.gated_progress(mapping[event['file']], event)
            elif kind=='downloaded':
                self.completed(mapping[event['file']])
            elif kind=='error':
                failure={'local_space':'space','copy_size':'write','version':'sdk',
                         'setup':'sdkError','download_size':'hash'}.get(event.get('stage'),failure)
            if self.stop.is_set() and kind in ('authorized','access_granted','downloaded'):
                raise StopQueue()

        try:
            RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
            sdk=ensure_sdk(RUNTIME_ROOT)
            if self.stop.is_set():
                raise StopQueue()
            # Fixed data only. The child removes its token directory on exit.
            with tempfile.TemporaryDirectory(dir=RUNTIME_ROOT) as tmp:
                worker, manifest=Path(tmp)/'worker.py', Path(tmp)/'manifest.json'
                worker.write_text(_CPU10_WORKER, encoding='utf-8')
                manifest.write_text(json.dumps(dict(_CPU10_REPO,files=[self.files[i] for i in ids])),encoding='utf-8')
                self.update(phase='auth')
                failure='authError'
                run_worker(sys.executable,worker,manifest,self.models,RUNTIME_ROOT,False,handle,sdk=sdk)
        except StopQueue:
            raise
        except Exception:
            self.failed(ids,failure)
        finally:
            self.update(auth=None,active=None)

    def fetch(self, item, local):
        for attempt in range(3):
            self.update(phase='fetch',done=0,attempt=attempt+1)
            try:
                size=0
                digest=hashlib.sha256()
                with urllib.request.urlopen(item['url'],timeout=120) as response, local.open('wb') as out:
                    while block:=response.read(BLOCK):
                        size+=len(block)
                        if size>item['bytes']:
                            raise ModelIssue('hash')
                        out.write(block)
                        digest.update(block)
                        self.update(done=size)
                if size!=item['bytes'] or digest.hexdigest()!=item['sha256']:
                    raise ModelIssue('hash')
                return
            except (OSError,http.client.HTTPException) as exc:
                if attempt==2 or (isinstance(exc,urllib.error.HTTPError) and exc.code in (401,403,404)):
                    raise ModelIssue('network') from None
                self.update(phase='retry')
                time.sleep(2**attempt)

    def public(self,i):
        item=self.files[i]
        dest=self.path(i)
        if dest.exists():
            if self.check(i)=='ok':
                return
            raise ModelIssue('incomplete')
        with tempfile.TemporaryDirectory() as tmp:
            if shutil.disk_usage(tmp).free<item['bytes']+512*1024**2:
                raise ModelIssue('space')
            local=Path(tmp)/'asset'
            self.fetch(item,local)
            dest.parent.mkdir(parents=True,exist_ok=True)
            part=dest.with_name('.'+dest.name+'.'+uuid.uuid4().hex+'.partial')
            try:
                self.update(phase='copy',done=0)
                with local.open('rb') as src, part.open('xb') as out:
                    while block:=src.read(BLOCK):
                        out.write(block)
                        self.update(done=out.tell())
                    self.update(phase='sync')
                if part.stat().st_size!=item['bytes']:
                    raise ModelIssue('write')
                # Preserve a concurrent manual upload. Never replace a known bad file.
                if dest.exists():
                    if self.check(i)=='ok':
                        return
                    raise ModelIssue('incomplete')
                part.rename(dest)
            finally:
                part.unlink(missing_ok=True)


def open_preparation(folder, previous):
    from IPython.display import display, HTML, JSON
    from google.colab import drive, output
    home=Path('/content/drive/MyDrive')
    if previous and previous.s['busy']:
        app=previous
    else:
        drive.mount('/content/drive')
        root=Path(folder).resolve()
        if not home.is_dir() or not root.is_relative_to(home.resolve()):
            raise ValueError('マイドライブ内の保存先を指定 / Select a folder in My Drive')
        models=root/'models'
        if models.is_symlink():
            raise ValueError('models フォルダーを確認 / Check the models folder')
        models.mkdir(parents=True,exist_ok=True)
        app=Preparation(models,_CPU10_FILES,drive.flush_and_unmount)
        app.dispatch('refresh')
    key='mv10.'+uuid.uuid4().hex
    if previous:
        previous.panel=''
    app.panel=key

    def callback(action, args=None):
        if app.panel!=key:
            return JSON({'error':'expired'})
        try:
            return JSON({'state':app.dispatch(action,args)})
        except ValueError as err:
            return JSON({'error':str(err)})
        except Exception:
            return JSON({'error':'driveError'})

    output.register_callback(key,callback)
    html,script=_CPU10_PANEL.split('<script>',1)
    display(HTML(html))
    data={'key':key,'root':'My Drive / '+' / '.join(app.models.relative_to(home.resolve()).parts),'files':[
        dict(group=s['group'],required=s['required'],path=s['folder']+'/'+s['name'],bytes=s['bytes'],
             gated=s['gated'],url=s.get('manual',s['url'])) for s in app.files]}
    output.eval_js(script.split('</script>',1)[0].replace('__DATA__',json.dumps(data)),ignore_result=True)
    return app
