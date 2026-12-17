"""Inference adapters for the trial checkpoints. No model downloads or training.
Sources for the graph definitions and weights:
https://github.com/EvgeneyBogatyrev/EfRLFN
https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md
https://github.com/XPixelGroup/BasicSR/blob/master/basicsr/archs/rrdbnet_arch.py
"""
import hashlib
import io

import torch
import torch.nn.functional as F

WEIGHTS = {
    'efrlfn': ('EfRLFN-x2.pt','fbfd1bb37973d2b8b53493c5b91c0ef106f74d200115250a8a025b8e6a121cb3',
               'https://drive.google.com/file/d/1VeoW94hN1X-8kxGXQSyR53YzRqF1htKQ/view'),
    'efrlfn4': ('EfRLFN-4x-model.pt','56a43a1071c447083f236a91e145b909d1a33beaeb0fc6ddf9f1c88b71620e1c',
                'https://drive.google.com/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view'),
    'general': ('realesr-general-x4v3.pth','8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292',
                'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth'),
    'wdn': ('realesr-general-wdn-x4v3.pth','1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca',
            'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-wdn-x4v3.pth'),
    'x2plus': ('RealESRGAN_x2plus.pth','49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb',
               'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth'),
}


def weights(kind,folder):
    name,digest,_=WEIGHTS[kind]
    data=(folder/name).read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError('Unexpected model file: '+name)
    tensors=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
    return tensors.get('params_ema',tensors.get('params',tensors))


class Scaler:
    def __init__(self,kind,folder):
        blend=kind=='general50'
        if blend:
            kind='general'
        name,digest,url=WEIGHTS[kind]
        tensors=weights(kind,folder)
        if blend:
            weak=weights('wdn',folder)
            tensors={k:torch.lerp(value,weak[k],.5) for k,value in tensors.items()}
        # Leave room for other processes on the shared Windows GPU.
        torch.cuda.set_per_process_memory_fraction(min(1,2048*2**20/torch.cuda.get_device_properties(0).total_memory))
        self.params={}
        for key,tensor in tensors.items():
            if tensor.ndim==4:
                tensor=tensor.contiguous(memory_format=torch.channels_last)
            self.params[key]=tensor.to(device='cuda',dtype=torch.float16)
        self.scale=4 if kind=='efrlfn4' else 2
        self.infer=self.efrlfn if kind=='efrlfn4' else getattr(self,kind)
        self.metadata=dict(checkpoint=name,sha256=digest,url=url,gpu=torch.cuda.get_device_name(),
                           torch=str(torch.__version__),cuda=torch.version.cuda,dtype='float16',
                           layout='channels_last',parameters=sum(t.numel() for t in tensors.values()))
        if kind=='general':
            self.metadata['denoise']=.5 if blend else 1.
            if blend:
                self.metadata['secondary']=WEIGHTS['wdn']

    def memory(self):
        return dict(peak_alloc_mib=round(torch.cuda.max_memory_allocated()/2**20,1),
                    peak_reserved_mib=round(torch.cuda.max_memory_reserved()/2**20,1))

    def conv(self,name,x):
        kernel=self.params[name+'.weight']
        return F.conv2d(x,kernel,self.params[name+'.bias'],padding=kernel.shape[-1]//2)

    def efrlfn(self,x):
        skip=self.conv('conv_1',x)
        y=skip
        for i in range(1,7):
            block=f'block_{i}.'
            z=y
            for k in range(1,4):
                z=self.conv(block+f'c{k}_r',z).tanh_()
            z=self.conv(block+'c5',z.add_(y))
            attention=F.conv1d(z.mean((2,3)).unsqueeze(1),self.params[block+'eca.conv.weight'],padding=1)
            y=z.mul_(attention.sigmoid_().view(1,-1,1,1))
        low=self.conv('conv_2',y.add_(skip))
        return F.pixel_shuffle(self.conv('upsampler.0',low),self.scale)

    def general(self,x):
        # SRVGGNetCompact. Native x4 output is area reduced to x2 on GPU.
        y=x
        for k in range(0,66,2):
            y=F.prelu(self.conv(f'body.{k}',y),self.params[f'body.{k+1}.weight'])
        full=F.pixel_shuffle(self.conv('body.66',y),4)
        full.add_(F.interpolate(x,scale_factor=4,mode='nearest')).clamp_(0,1)
        return F.avg_pool2d(full,2)

    def x2plus(self,x):
        # RRDBNet x2 processes a pixel-unshuffled tensor and upsamples twice.
        skip=self.conv('conv_first',F.pixel_unshuffle(x,2))
        y=skip
        for i in range(23):
            z=y
            for j in range(1,4):
                prefix=f'body.{i}.rdb{j}.conv'
                dense=z
                for k in range(1,5):
                    features=F.leaky_relu_(self.conv(prefix+str(k),dense),.2)
                    dense=torch.cat((dense,features),dim=1)
                z=z+self.conv(prefix+'5',dense)*.2
            y=y+z*.2
        y=self.conv('conv_body',y).add_(skip)
        for k in (1,2):
            y=F.leaky_relu_(self.conv(f'conv_up{k}',F.interpolate(y,scale_factor=2,mode='nearest')),.2)
        return self.conv('conv_last',F.leaky_relu_(self.conv('conv_hr',y),.2))

    @torch.inference_mode()
    def __call__(self,raw,width,height,*,postprocess=None):
        rgb=torch.frombuffer(bytearray(raw),dtype=torch.uint8).view(1,height,width,3)
        x=rgb.permute(0,3,1,2).to('cuda',torch.float16).div_(255.)
        y=self.infer(x)
        if postprocess is not None:
            y=postprocess(y)
        if not torch.isfinite(y).all().item():
            raise ValueError('Model returned non-finite values')
        y=y.clamp_(0,1).mul_(255.).round_().to(torch.uint8)
        return y[0].permute(1,2,0).contiguous().cpu().numpy().tobytes()
