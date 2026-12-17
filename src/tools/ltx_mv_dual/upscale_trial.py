"""Local #11 comparison only. Process one frame at a time, retain exact audio packets."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
MODELS = ('cpu', 'efrlfn', 'general50', 'general', 'x2plus')


def probe(path):
    data = sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',path])
    streams = json.loads(data)['streams']
    video = next(s for s in streams if s['codec_type']=='video')
    if video['avg_frame_rate']!='24/1' or video['r_frame_rate']!='24/1':
        raise ValueError('Expected a 24 fps MV clip')
    audio = next((s for s in streams if s['codec_type']=='audio'),None)
    digest = None
    if audio:
        digest = sp.check_output(['ffmpeg','-nostdin','-v','error','-i',path,'-map','0:a:0',
                                  '-c','copy','-f','hash','-hash','sha256','-']).decode().strip()
    return dict(width=video['width'],height=video['height'],frames=int(video['nb_frames']),
                transfer=video.get('color_transfer','iec61966-2-1'),audio_sha256=digest,
                audio_length=audio.get('duration') if audio else None)


def process(source, dest, info, scaler, count, on_frame=None, output_size=None):
    w,h = info['width'], info['height']
    ow,oh = output_size or (2*w,2*h)
    cpu = scaler is None
    fmt,bpp = ('rgba',4) if cpu else ('rgb24',3)
    folder = dest.parent
    folder.mkdir(parents=True,exist_ok=True)
    if dest.exists():
        raise FileExistsError(dest)
    tmp = folder/(uuid.uuid4().hex+'.mp4')
    decode = ['ffmpeg','-nostdin','-loglevel','error','-threads','3','-i',source,'-an',
              '-frames:v',str(count),'-vf','scale=in_color_matrix=bt709','-f','rawvideo','-pix_fmt',fmt,'-']
    encode = ['ffmpeg','-nostdin','-loglevel','error','-n','-f','rawvideo','-pix_fmt',fmt,
              '-video_size',f'{ow}x{oh}','-framerate','24','-i','-','-i',source,
              '-map','0:v:0','-map','1:a:0?','-c:a','copy','-c:v','libx264','-threads','6',
              '-crf','16','-preset','veryfast','-vf','scale=out_color_matrix=bt709:out_range=tv',
              '-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709',
              '-color_trc',info['transfer'],'-color_range','tv','-movflags','+faststart']
    if count!=info['frames']:
        encode.extend(['-t',f'{count/24:.9f}'])
    times = []
    children = []
    t0 = time.perf_counter()
    try:
        reader=sp.Popen(decode,stdout=sp.PIPE)
        children.append(reader)
        writer=sp.Popen([*encode,tmp],stdin=sp.PIPE)
        children.append(writer)
        if cpu:
            node=sp.Popen(['node',HERE/'upscale_cpu.cjs',str(w),str(h)],stdin=sp.PIPE,stdout=sp.PIPE)
            children.append(node)
        for i in range(count):
            raw = reader.stdout.read(w*h*bpp)
            if len(raw)!=w*h*bpp:
                raise ValueError(f'Failed to read frame {i}')
            begin = time.perf_counter()
            if cpu:
                node.stdin.write(raw)
                node.stdin.flush()
                result=node.stdout.read(w*h*4*bpp)
            else:
                result=scaler(raw,w,h)
            times.append(time.perf_counter()-begin)
            if len(result)!=ow*oh*bpp:
                raise ValueError(f'Invalid result at frame {i}')
            writer.stdin.write(result)
            if on_frame:
                on_frame(i+1, count)
            elif (i+1)%60==0:
                print(dest.name,i+1,count,round(time.perf_counter()-t0,2),flush=True)
        writer.stdin.close()
        if cpu:
            node.stdin.close()
        for proc in children:
            if proc.wait(timeout=90):
                raise sp.CalledProcessError(proc.returncode,proc.args)
        elapsed = time.perf_counter()-t0
        check=probe(tmp)
        if (check['width'],check['height'],check['frames'])!=(ow,oh,count):
            raise ValueError('Unexpected shape or frame count')
        if count==info['frames'] and (info['audio_sha256'],info['audio_length'])!=(check['audio_sha256'],check['audio_length']):
            raise ValueError('Audio changed')
        tmp.replace(dest)
        return dict(frames=count,wall_s=elapsed,fps=count/elapsed,filter_s=sum(times),
                    median_ms=1000*statistics.median(times),mb=dest.stat().st_size/1e6,output=check)
    finally:
        for proc in children:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            for stream in (proc.stdin,proc.stdout):
                if stream:
                    stream.close()
        tmp.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=MODELS)
    parser.add_argument('--menu',action='store_true',help='Select MV clips and model locally')
    parser.add_argument('--models',type=Path)
    parser.add_argument('--library',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--frames',type=int,help='Short feasibility run. Default is full clips.')
    parser.add_argument('clips',type=Path,nargs='*')
    args=parser.parse_args()
    if args.menu:
        if not args.clips:
            import tkinter as tk
            from tkinter.filedialog import askopenfilenames
            win=tk.Tk()
            win.withdraw()
            args.clips=list(map(Path,askopenfilenames(parent=win,
                title='24fpsのMVクリップを選択 / Choose 24 fps clips',filetypes=[('MV','*.mp4')])))
            win.destroy()
            if not args.clips:
                return
        if not args.model:
            choices={'1':'efrlfn','2':'general50','3':'general','4':'x2plus','5':'cpu'}
            print('1   EfRLFN x2\n2   Real-ESRGAN general-x4v3 (0.5)\n'
                  '3   Real-ESRGAN general-x4v3 (1.0)\n4   RealESRGAN x2plus\n5   MV Clip Studio Web CPU')
            while not args.model:
                args.model=choices.get(input('モデル番号 / Model [1] > ').strip() or '1')
        args.out=args.out/datetime.now().strftime('run-%Y%m%d-%H%M%S-%f')
        print('保存先 / Save to',args.out/args.model,flush=True)
    if not args.clips or not args.model:
        parser.error('Select a model and input clips or use --menu')
    if len({src.name.casefold() for src in args.clips})!=len(args.clips):
        parser.error('同名の素材は別々に実行してください / Run clips with duplicate names separately')
    if args.frames is not None and args.frames<1:
        parser.error('--frames must be positive')
    if args.library:
        sys.path.insert(0,str(args.library.resolve()))
    args.out.mkdir(parents=True,exist_ok=True)
    report=args.out/(args.model+'.json')
    if report.exists():
        raise FileExistsError(report)
    start=time.perf_counter()
    record=dict(model=args.model,clips=[],fps_in=24)
    scaler=None
    if args.model!='cpu':
        if not args.models:
            parser.error('Specify the directory containing the model weights')
        from upscale_models import Scaler
        scaler=Scaler(args.model,args.models)
        record.update(scaler.metadata)
    record['start_s']=time.perf_counter()-start
    prior=None
    for src in args.clips:
        info=probe(src)
        shape=(info['width'],info['height'])
        if scaler and prior!=shape:
            warm=time.perf_counter()
            scaler(bytes(shape[0]*shape[1]*3),*shape)
            record['warm_s']=time.perf_counter()-warm
        prior=shape
        output=args.out/args.model/src.name
        stats=process(src,output,info,scaler,min(args.frames or info['frames'],info['frames']))
        row=dict(input=info,clip=src.name,**stats)
        record['clips'].append(row)
        if scaler:
            record.update(scaler.memory())
        print(args.model,src.name,'fps',round(row['fps'],2),'time',round(row['wall_s'],2),
              'peak MiB',record.get('peak_alloc_mib'),flush=True)
        report.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    total=sum(row['wall_s'] for row in record['clips'])
    print('完了 / Completed',len(record['clips']),'clips',round(total,2),'s',
          round(sum(row['frames'] for row in record['clips'])/total,2),'fps')


if __name__=='__main__':
    main()
