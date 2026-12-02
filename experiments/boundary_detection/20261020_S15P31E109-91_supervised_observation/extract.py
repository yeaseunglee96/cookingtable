"""Label-free 2fps difference and frozen MobileNetV3-small feature extraction."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import cv2
import imageio_ffmpeg
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small,MobileNet_V3_Small_Weights
from run import ROOT,HERE,sha,dump


def descriptors(rgb):
    # Keep entire image through letterboxing; do not use labels to crop regions.
    small=np.stack([cv2.resize(x,(32,32),interpolation=cv2.INTER_AREA) for x in rgb])
    gray=np.stack([cv2.cvtColor(x,cv2.COLOR_RGB2GRAY) for x in small]).astype(np.float32)/255
    tiles=small.reshape(len(small),4,8,4,8,3).mean(axis=(2,4)).reshape(len(small),48).astype(np.float32)/255
    hist=[]
    for x in small:
        hsv=cv2.cvtColor(x,cv2.COLOR_RGB2HSV)
        h=np.histogramdd(hsv.reshape(-1,3),bins=(8,4,4),range=((0,180),(0,256),(0,256)))[0].ravel()/1024
        hist.append(h)
    return gray,tiles,np.asarray(hist,dtype=np.float32)


def difference(gray,tiles,hist):
    values=[]
    for lag in [1,2,4,8,16]:
        previous=np.maximum(np.arange(len(gray))-lag,0)
        delta=np.abs(gray-gray[previous])
        tile_delta=delta.reshape(len(delta),4,8,4,8).mean(axis=(2,4)).reshape(len(delta),16)
        rgb_delta=np.abs(tiles-tiles[previous])
        hist_delta=np.abs(hist-hist[previous]).sum(axis=1,keepdims=True)
        values.append(np.concatenate([tile_delta,rgb_delta,hist_delta],axis=1))
    return np.concatenate(values,axis=1).astype(np.float32)


def main(args):
    cohort_path=HERE/'runs/20261020_cohort_audit_v1/cohort.json'
    cohort=json.loads(cohort_path.read_text(encoding='utf-8'))
    out=HERE/'runs'/args.run
    if out.exists():raise RuntimeError('Output exists')
    out.mkdir(parents=True)
    assert torch.cuda.is_available()
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark=False
    torch.backends.cuda.matmul.allow_tf32=False
    model=nn.Sequential(mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1).features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).cuda().eval()
    mean=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None]
    std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
    weights=Path(torch.hub.get_dir())/'checkpoints/mobilenet_v3_small-047dcff4.pth'
    protocol=dict(jira='S15P31E109-91',status='running',cohort_sha256=sha(cohort_path),code_sha256=sha(__file__),
                  weights_sha256=sha(weights),encoder='mobilenet_v3_small.features IMAGENET1K_V1',encoder_parameters=sum(p.numel() for p in model.parameters()),
                  torch=torch.__version__,opencv=cv2.__version__,device=torch.cuda.get_device_name(),fps=2,batch=args.batch,
                  resize='RGB aspect preserving letterbox 224x224, ImageNet normalize',precision='float32',
                  diff='4x4 tiled gray abs change, 4x4 RGB mean abs change, HSV 8x4x4 histogram L1; past lags .5/1/2/4/8 seconds',
                  labels_used=False,paid_calls=0,original_worktree_untouched=True)
    dump(out/'protocol.json',protocol)
    with torch.inference_mode():
        for _ in range(4):model(torch.zeros(args.batch,3,224,224,device='cuda'))
    torch.cuda.synchronize()
    receipts={}
    excluded=json.loads((HERE/args.exclude_receipts).read_text(encoding='utf-8')) if args.exclude_receipts else {}
    selected=[v for v in cohort['videos'] if v['id'] not in excluded and (not args.cached_only or (ROOT/v['cache_path']).is_file())]
    protocol['excluded_existing_receipts']=dict(path=args.exclude_receipts,sha256=sha(HERE/args.exclude_receipts)) if args.exclude_receipts else None
    protocol['actual_input_ids']=[v['id'] for v in selected]
    protocol['cached_subset_only']=args.cached_only
    dump(out/'protocol.json',protocol)
    for video in selected:
        source=ROOT/video['cache_path']
        waiting=0
        while not source.is_file():
            fetch=HERE/'runs/20261020_selected_lfs_fetch_v1/receipt.json'
            if fetch.exists() and json.loads(fetch.read_text(encoding='utf-8')).get('status')=='failed':raise RuntimeError('Media fetch failed')
            if waiting>=3600:raise RuntimeError('Media acquisition timed out')
            if waiting%60==0:print(json.dumps(dict(waiting_for=video['id'],wait_seconds=waiting)),flush=True)
            time.sleep(5);waiting+=5
        start=time.perf_counter()
        assert sha(source)==video['oid']
        hash_s=time.perf_counter()-start
        command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(source),'-an','-vf',
                 'fps=2:start_time=0,scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2',
                 '-f','rawvideo','-pix_fmt','rgb24','-']
        start=time.perf_counter()
        features=[];grays=[];tiles=[];hists=[];gpu_s=0.;cpu_s=0.;wait_s=0.
        torch.cuda.reset_peak_memory_stats()
        with (out/(video['id']+'.ffmpeg.log')).open('wb') as log:
            process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=log)
            with torch.inference_mode():
                while True:
                    t=time.perf_counter();raw=process.stdout.read(224*224*3*args.batch);wait_s+=time.perf_counter()-t
                    if not raw:break
                    assert len(raw)%(224*224*3)==0
                    frames=np.frombuffer(raw,np.uint8).reshape(-1,224,224,3).copy()
                    t=time.perf_counter()
                    x=torch.as_tensor(frames,device='cuda').permute(0,3,1,2).float()/255
                    embedding=model((x-mean)/std).cpu().numpy()
                    gpu_s+=time.perf_counter()-t
                    t=time.perf_counter();g,m,h=descriptors(frames);cpu_s+=time.perf_counter()-t
                    features.append(embedding);grays.append(g);tiles.append(m);hists.append(h)
            assert process.wait()==0
        vector=np.concatenate(features)
        diff=difference(np.concatenate(grays),np.concatenate(tiles),np.concatenate(hists))
        elapsed=time.perf_counter()-start
        times=np.arange(len(vector),dtype=np.float64)/2
        assert abs(len(vector)/2-video['duration_s'])<.6,(video['id'],len(vector),video['duration_s'])
        assert np.isfinite(vector).all() and np.isfinite(diff).all()
        target=out/'features'/(video['id']+'.npz');target.parent.mkdir(exist_ok=True)
        np.savez_compressed(target,vector=vector,diff=diff,times=times)
        receipts[video['id']]=dict(oid=video['oid'],source=target.relative_to(ROOT).as_posix(),sha256=sha(target),
                                     samples=len(vector),duration_s=video['duration_s'],processing_s=elapsed,hash_s=hash_s,
                                     gpu_with_transfers_s=gpu_s,descriptor_cpu_s=cpu_s,decoder_pipe_wait_s=wait_s,
                                     peak_gpu_allocated_mb=torch.cuda.max_memory_allocated()/1024**2)
        dump(out/'receipts.json',receipts)
        print(json.dumps(dict(video=video['id'],completed=len(receipts),total=len(selected),seconds=elapsed)),flush=True)
    protocol.update(status='completed',video_count=len(receipts),total_processing_s=sum(v['processing_s'] for v in receipts.values()))
    assert sha(__file__)==protocol['code_sha256']
    dump(out/'protocol.json',protocol)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',default='20261020_features_mobile_diff_v1');p.add_argument('--batch',type=int,default=32)
    p.add_argument('--cached-only',action='store_true',help='Explicit partial extraction; never present as full-cohort results')
    p.add_argument('--exclude-receipts',help='Reuse existing completed features without repeating their extraction')
    main(p.parse_args())
