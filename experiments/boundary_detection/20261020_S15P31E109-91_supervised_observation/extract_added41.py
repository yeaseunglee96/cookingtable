"""Extract only the newly checked bok-choy video; reuse all completed 40-video features."""
import json
import subprocess
import time
import imageio_ffmpeg
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small,MobileNet_V3_Small_Weights
from extract import descriptors,difference
from run import HERE,ROOT,sha,dump


def main():
    out=HERE/'runs/20261020_features_added41_v1'
    if out.exists():raise RuntimeError('Run exists')
    out.mkdir(parents=True)
    cohort_path=HERE/'runs/20261020_cohort_audit_v2/cohort.json'
    cohort=json.loads(cohort_path.read_text(encoding='utf-8'))
    video=next(v for v in cohort['videos'] if v['id']=='dbb916187486')
    source=ROOT/video['cache_path'];assert sha(source)==video['oid']
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False
    model=nn.Sequential(mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1).features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).cuda().eval()
    protocol=dict(jira='S15P31E109-91',status='running',cohort_sha256=sha(cohort_path),code_sha256=sha(__file__),
                  shared_feature_code_sha256=sha(HERE/'extract.py'),encoder='mobilenet_v3_small.features IMAGENET1K_V1',
                  fps=2,batch=32,precision='float32',actual_input_ids=[video['id']],labels_used=False,paid_calls=0,
                  note='Identical letterbox/normalization/difference definitions. One added video decoded before GPU encoding; timing schedule differs from pipelined extraction of the first 40.')
    dump(out/'protocol.json',protocol)
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(source),'-an','-vf',
             'fps=2:start_time=0,scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2',
             '-f','rawvideo','-pix_fmt','rgb24','-']
    started=time.perf_counter();proc=subprocess.run(command,capture_output=True);assert proc.returncode==0
    frames=np.frombuffer(proc.stdout,np.uint8).reshape(-1,224,224,3).copy();decode_s=time.perf_counter()-started
    mean=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None];std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
    features=[];gpu_start=time.perf_counter()
    with torch.inference_mode():
        for begin in range(0,len(frames),32):
            x=torch.as_tensor(frames[begin:begin+32],device='cuda').permute(0,3,1,2).float()/255
            features.append(model((x-mean)/std).cpu().numpy())
    gpu_s=time.perf_counter()-gpu_start;g,t,h=descriptors(frames);diff=difference(g,t,h);vector=np.concatenate(features)
    assert abs(len(vector)/2-video['duration_s'])<.6
    target=out/'features'/(video['id']+'.npz');target.parent.mkdir(exist_ok=True)
    np.savez_compressed(target,vector=vector,diff=diff,times=np.arange(len(vector))/2)
    dump(out/'receipts.json',{video['id']:dict(oid=video['oid'],source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(vector),duration_s=video['duration_s'],decode_s=decode_s,gpu_with_transfers_s=gpu_s,processing_s=time.perf_counter()-started)})
    assert sha(__file__)==protocol['code_sha256'] and sha(HERE/'extract.py')==protocol['shared_feature_code_sha256']
    protocol.update(status='completed');dump(out/'protocol.json',protocol);print('Added checked bok-choy video features completed',flush=True)


if __name__=='__main__':main()
