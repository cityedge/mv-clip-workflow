"""Read-only checks for MV Clip Local. Never install packages or load model weights."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from vocal_worker import MODEL as VOCALS, SHA256 as VOCAL_HASH
from select_upscale import MODEL as UPSCALE_HASH
from upscale_profiles import LIVE_NAME, LIVE_HASH

HERE = Path(__file__).resolve().parent
UPSCALE = 'EfRLFN-4x-model.pt'
LOADERS = {'UNETLoader':('unet_name',), 'CLIPLoader':('clip_name',),
           'DualCLIPLoader':('clip_name1','clip_name2'), 'VAELoader':('vae_name',),
           'LatentUpscaleModelLoader':('model_name',), 'ComfyUILTX25MSRICLoRALoader':('lora_name',),
           'LoraLoaderModelOnly':('lora_name',)}


def local_paths():
    path = HERE/'local-paths.json'
    if not path.exists():
        return {}
    data = json.loads(path.read_text('utf-8-sig'))
    keys = {'demucs_packages','upscale_packages','demucs_models','upscale_models','portrait_tools'}
    if not isinstance(data,dict) or any(k not in keys or not isinstance(v,str) for k,v in data.items()):
        raise ValueError('local-paths.json を確認 / Check local-paths.example.json')
    return {k:(HERE/v).resolve() for k,v in data.items() if v}


def weight(paths, feature, root, *, live=False):
    name, folder = (VOCALS,'demucs') if feature=='demucs' else (UPSCALE,'upscale_models')
    if live:
        name = LIVE_NAME
    locations = [paths.get(feature+'_models'), HERE/'models'/folder]
    if root:
        locations.append(root/'models'/folder)
    files = [loc/name for loc in locations if loc]
    return next((p for p in files if p.is_file()),files[0])


def graph_rows(graph, nodes, *, apply=False):
    """Resolve only loader inputs, using exactly the strings returned by that loader."""
    rows = []
    kinds = {n['class_type'] for n in graph.values()}
    for kind in sorted(kinds):
        rows.append(('ok' if kind in nodes else 'missing',kind,''))
    for n in graph.values():
        kind = n['class_type']
        spec = nodes.get(kind,{}).get('input',{})
        for key in LOADERS.get(kind,()):
            name = n['inputs'][key].replace('\\','/').split('/')[-1]
            definition = spec.get('required',{}).get(key) or spec.get('optional',{}).get(key)
            options = None
            if definition:
                if isinstance(definition[0],list):
                    options = definition[0]
                elif len(definition)>1 and isinstance(definition[1],dict):
                    options = definition[1].get('options')
            if not isinstance(options,list):
                rows.append(('unknown',name,kind))
                continue
            matches = sorted({s for s in options if isinstance(s,str)
                              and s.replace('\\','/').split('/')[-1].casefold()==name.casefold()})
            if len(matches)==1:
                if apply:
                    n['inputs'][key] = matches[0]
                rows.append(('ok',name,matches[0] if matches[0]!=name else kind))
            else:
                rows.append(('ambiguous' if matches else 'missing',name,' · '.join(matches) or kind))
    return list(dict.fromkeys(rows))


def validate(graph, nodes):
    rows = graph_rows(graph,nodes,apply=True)
    errors = [name+' ('+detail+')' if detail else name for state,name,detail in rows
              if state in ('ambiguous','missing')]
    if errors:
        raise ValueError('不足または同名候補 / Missing or ambiguous: '+' · '.join(errors))


def worker_env(paths, feature):
    env = dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
    if feature=='demucs':
        env['CUDA_VISIBLE_DEVICES']=''
    if feature+'_packages' in paths:
        env['PYTHONPATH']=str(paths[feature+'_packages'])
    return env


def weight_row(file, digest):
    try:
        sha = hashlib.sha256()
        with file.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):
                sha.update(block)
        status = 'ok' if sha.hexdigest()==digest else 'invalid'
    except OSError:
        status = 'missing'
    return status,file.name,str(file)


def worker_rows(paths, feature, root):
    rows = [weight_row(weight(paths,feature,root), VOCAL_HASH if feature=='demucs' else UPSCALE_HASH)]
    if feature == 'upscale':
        rows.append(weight_row(weight(paths,feature,root,live=True), LIVE_HASH))
        if any(row[0]=='ok' for row in rows):
            rows = [('optional' if s=='missing' else s,n,d) for s,n,d in rows]
    # Import in a short-lived process with the same Python and paths as the worker.
    name, code = (
        ('Demucs · CPU', 'import torch,numpy,julius,torchaudio; from demucs.states import load_model; '
         'from demucs.apply import apply_model; print(torch.__version__)') if feature=='demucs' else
        ('PyTorch · CUDA', 'import torch,numpy; torch.zeros(1).numpy(); print(torch.__version__); '
         'print(torch.cuda.get_device_name(0)) if torch.cuda.is_available() else sys.exit("CUDA unavailable")'))
    try:
        p = subprocess.run([sys.executable,'-X','utf8','-B','-c','import sys; '+code],
                           cwd=HERE,env=worker_env(paths,feature),capture_output=True,
                           encoding='utf-8',errors='replace',timeout=60)
        rows.append(('invalid' if p.returncode else 'ok',name,
                     (p.stderr if p.returncode else p.stdout).strip()[-380:]))
    except (OSError,subprocess.TimeoutExpired) as exc:
        rows.append(('invalid',name,str(exc)[:220]))
    return rows


def base_rows():
    rows = [('ok','Python',sys.version.split()[0]+' · '+sys.executable)]
    for label,module in [('Pillow','PIL.Image'),('websocket-client','websocket'),('Tk','tkinter')]:
        try:
            lib = importlib.import_module(module)
            if module=='websocket' and not hasattr(lib,'create_connection'):
                raise ImportError('Install websocket-client')
            rows.append(('ok',label,getattr(lib,'__version__','')))
        except Exception as exc:
            rows.append(('optional' if module=='tkinter' else 'missing',label,str(exc)))
    for name in ('ffmpeg','ffprobe'):
        exe = shutil.which(name)
        if not exe:
            rows.append(('missing',name,'PATH / ffmpeg/bin'))
            continue
        try:
            p = subprocess.run([exe,'-version'],capture_output=True,timeout=6,check=True)
            rows.append(('ok',name,exe))
        except (OSError,subprocess.SubprocessError) as exc:
            rows.append(('invalid',name,str(exc)))
    return rows
