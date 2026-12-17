"""Single-use CPU worker. Only load the pinned Studio HTDemucs checkpoint."""
import hashlib
import os
from pathlib import Path
import sys
import wave

MODEL = '955717e8-8726e21a.th'
MODEL_URL = 'https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/'+MODEL
SHA256 = '8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4'
SIZE = 84141911


def run(checkpoint, source, output):
    import numpy as np
    import torch
    import julius
    from demucs.states import load_model
    from demucs.apply import apply_model

    torch.set_num_threads(max(1,min(os.cpu_count() or 2,6)))
    torch.manual_seed(1)
    # This legacy checkpoint contains pickled objects. Check the *same bytes*
    # passed to torch.load. Never deserialize arbitrary files from Drive.
    import io
    with open(checkpoint,'rb') as f:
        data = f.read(SIZE+1)
    if hashlib.sha256(data).hexdigest()!=SHA256:
        raise ValueError('Demucs SHA-256 mismatch')
    model = load_model(torch.load(io.BytesIO(data),map_location='cpu',weights_only=False)).eval()
    del data
    with wave.open(str(source),'rb') as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth())!=(48000,2,2):
            raise ValueError('Unexpected PCM format')
        n = f.getnframes()
        pcm = np.frombuffer(f.readframes(n),dtype='<i2').reshape(n,2).astype(np.float32)
    with torch.inference_mode():
        mix = julius.resample_frac(torch.from_numpy(pcm).T/32768,48000,model.samplerate)
        mono = mix.mean(0)
        mean, std = mono.mean(), mono.std().clamp_min(1e-8)
        mix = (mix-mean)/std
        stems = apply_model(model,mix[None],device='cpu',shifts=1,split=True,overlap=.25,
                            progress=True,num_workers=0)
        vocal = stems[0,model.sources.index('vocals')]*std+mean
        del stems, mix, mono, pcm
        vocal = julius.resample_frac(vocal,model.samplerate,48000)
        if abs(vocal.shape[-1]-n)>96 or not torch.isfinite(vocal).all():
            raise RuntimeError('Demucs sample alignment failed')
        if vocal.shape[-1]<n:
            vocal = torch.nn.functional.pad(vocal,(0,n-vocal.shape[-1]))
        vocal = vocal[:,:n]/max(1.,float(vocal.abs().max())/.99)
        samples = (vocal.T*32767).round().short().contiguous().numpy()
    with wave.open(str(output),'wb') as f:
        f.setparams((2,2,48000,n,'NONE','not compressed'))
        f.writeframes(samples.tobytes())


if __name__=='__main__':
    run(*sys.argv[1:])
