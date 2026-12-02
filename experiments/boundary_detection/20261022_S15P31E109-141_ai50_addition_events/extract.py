"""Label-free dense spatial features at actual observed PTS, no ROI fitted on case."""
import argparse,pathlib,re,subprocess,time
import numpy as np,torch,cv2,imageio_ffmpeg
from torch import nn
from torchvision.models import mobilenet_v3_small
from common import *
WEIGHTS=pathlib.Path.home()/'.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth'
FILTER="setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,(floor(prev_selected_t*5+0.00001)+1)/5-0.000001)',scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2,showinfo"
def decode(media,logfile):
 cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-nostdin','-threads','2','-i',str(media),'-an','-vf',FILTER,'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
 r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE);log=r.stderr.decode('utf-8',errors='replace');logfile.write_text(log,encoding='utf-8')
 if r.returncode:raise RuntimeError(log[-2000:])
 assert len(r.stdout)%(224*224*3)==0
 f=np.frombuffer(r.stdout,np.uint8).reshape(-1,224,224,3)
 t=np.array([float(x) for x in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log)])
 assert len(f)==len(t)>0 and np.all(np.diff(t)>0)
 assert len(np.unique(np.floor(t*5+1e-4)))==len(t),'duplicate0.2s buckets'
 return f,t
def spatial(frames):
 f=np.stack([cv2.resize(x,(96,96),interpolation=cv2.INTER_AREA) for x in frames]).astype(np.float32)/255
 gray=np.stack([cv2.cvtColor(x,cv2.COLOR_RGB2GRAY) for x in f]);d=np.zeros_like(f);dg=np.zeros_like(gray);d[1:]=abs(f[1:]-f[:-1]);dg[1:]=abs(gray[1:]-gray[:-1])
 dt=d.reshape(-1,3,32,3,32,3).mean((2,4));gt=dg.reshape(-1,3,32,3,32)
 delta=np.concatenate([dt,gt.mean((2,4))[...,None],gt.std((2,4))[...,None]],-1).reshape(-1,45)
 rgb=f.reshape(-1,3,32,3,32,3).mean((2,4)).reshape(-1,27)
 return delta,rgb
def main():
 pa=argparse.ArgumentParser();pa.add_argument('--limit',type=int);a=pa.parse_args();freeze_protocol()
 torch.set_num_threads(4);torch.manual_seed(0);torch.backends.cudnn.benchmark=False
 out=H/'features5';out.mkdir(exist_ok=True);logs=H/'decode-logs';logs.mkdir(exist_ok=True)
 cfg=dict(code_sha256=sha(__file__),weights_sha256=sha(WEIGHTS),filter=FILTER,ffmpeg_sha256=sha(imageio_ffmpeg.get_ffmpeg_exe()),torch=torch.__version__,device=torch.cuda.get_device_name(0),spatial_dim=2304,motion_dim=72,dtype='FP32 compute/FP16 feature storage',actual_PTS=True,ROI='whole aspect-preserving frame, fixed spatial pooling2x2, not hand detector')
 if (out/'extractor.json').exists():assert read(out/'extractor.json')==cfg
 else:dump(out/'extractor.json',cfg)
 net=mobilenet_v3_small(weights=None);net.load_state_dict(torch.load(WEIGHTS,map_location='cpu',weights_only=True));model=nn.Sequential(net.features,nn.AdaptiveAvgPool2d((2,2)),nn.Flatten()).cuda().eval().requires_grad_(False)
 mean=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None];std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
 vs=videos()[:a.limit];begin=time.perf_counter()
 for j,v in enumerate(vs):
  dest=out/(v['id']+'.npz');receipt=dest.with_suffix('.json')
  if dest.exists():assert sha(dest)==read(receipt)['sha256'];continue
  started=time.perf_counter();media=OLD/v['media_path'];assert sha(media)==v['id'];f,t=decode(media,logs/(v['id']+'.log'));decode_s=time.perf_counter()-started
  em=[];enc=time.perf_counter()
  with torch.inference_mode():
   for k in range(0,len(f),64):
    x=torch.from_numpy(f[k:k+64].copy()).cuda().permute(0,3,1,2).float()/255;em.append(model((x-mean)/std).cpu().numpy().astype(np.float16))
  encode_s=time.perf_counter()-enc;diff,rgb=spatial(f)
  np.savez_compressed(dest,timestamps_s=t,spatial=np.concatenate(em),motion=np.column_stack([diff,rgb]).astype(np.float16),support_intervals_s=np.column_stack([np.r_[t[0],t[:-1]],t]),media_sha256=v['id'])
  dump(receipt,dict(id=v['id'],sha256=sha(dest),samples=len(t),decode_s=decode_s,encode_s=encode_s,wall_s=time.perf_counter()-started,media_sha256=v['id']))
  print(f'{j+1}/{len(vs)} {v["id"][:12]} {len(t)} observations {time.perf_counter()-started:.1f}s',flush=True)
  del f,em,diff,rgb
 dump(H/'extraction-complete.json',dict(clips=len(vs),samples=sum(read(out/(v['id']+'.json'))['samples'] for v in vs),elapsed_this_invocation_s=time.perf_counter()-begin,extractor_sha256=sha(out/'extractor.json')))
if __name__=='__main__':main()
