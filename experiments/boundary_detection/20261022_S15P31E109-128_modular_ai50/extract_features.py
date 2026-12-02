"""Label-free, timestamp-preserving 1 Hz frozen MobileNet and 3x3 differences."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

import cv2
import imageio_ffmpeg
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small

from prepare_data import HERE, ROOT, atomic_json, digest, sha

WEIGHTS = Path('C:/Users/SSAFY/.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth')
FILTER = "setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2,showinfo"


def spatial_difference(frames):
    """Adjacent observed samples: 9 tiles x (RGB abs mean + gray abs mean/std)."""
    small=np.stack([cv2.resize(f,(96,96),interpolation=cv2.INTER_AREA) for f in frames]).astype(np.float32)/255
    gray=np.stack([cv2.cvtColor(f,cv2.COLOR_RGB2GRAY) for f in small])
    rgb_delta=np.zeros_like(small)
    gray_delta=np.zeros_like(gray)
    rgb_delta[1:]=np.abs(small[1:]-small[:-1])
    gray_delta[1:]=np.abs(gray[1:]-gray[:-1])
    rgb_tiles=rgb_delta.reshape(len(frames),3,32,3,32,3).mean(axis=(2,4))
    gray_tiles=gray_delta.reshape(len(frames),3,32,3,32)
    features=np.concatenate([rgb_tiles,gray_tiles.mean(axis=(2,4))[...,None],
                             gray_tiles.std(axis=(2,4))[...,None]],axis=-1).reshape(len(frames),45)
    valid=np.ones(len(frames),dtype=bool)
    valid[0]=False
    return features.astype(np.float32),valid


def decode(media):
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-nostdin','-threads','2',
             '-i',str(media),'-an','-vf',FILTER,'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    start=time.perf_counter()
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
    log=result.stderr.decode('utf-8',errors='replace')
    if result.returncode:
        raise RuntimeError(log[-4000:])
    assert len(result.stdout)%(224*224*3)==0, 'incomplete decoded frame'
    frames=np.frombuffer(result.stdout,np.uint8).reshape(-1,224,224,3)
    times=np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log)],dtype=np.float64)
    assert len(times)==len(frames)>0,(len(times),len(frames),log[-1000:])
    assert np.isfinite(times).all() and (np.diff(times)>0).all()
    assert len(np.unique(np.floor(times+1e-6)))==len(times),'duplicate sampling buckets'
    return frames,times,time.perf_counter()-start,command


def config():
    assert WEIGHTS.is_file(),'Existing local weights required; downloads forbidden'
    return dict(schema='modular-ai50-extractor-v1',code_sha256=sha(__file__),
                weights_sha256=sha(WEIGHTS),encoder='mobilenet_v3_small.features + adaptive average pool, 576D',
                sampling='First decoded frame in each integer-second bucket; no frame synthesis or padding',
                timestamps='Actual FFmpeg decoded PTS relative to first frame; showinfo precision',
                ffmpeg_filter=FILTER,ffmpeg_sha256=sha(imageio_ffmpeg.get_ffmpeg_exe()),
                torch_version=torch.__version__,cv2_version=cv2.__version__,
                embedding='RGB aspect-preserving black letterbox 224x224, float32 /255, ImageNet mean/std; no embedding L2 normalization',
                difference='Resize letterboxed RGB to 96x96 INTER_AREA; 3x3 tiles, each 32x32; per tile RGB absolute mean and grayscale absolute mean/std; row-major 45D',
                comparisons='Current versus immediately previous sampled frame in same clip; first zero and invalid',
                support='[previous_sample_time,current_sample_time]; first [current,current]. Endpoint union hull for two discrete observations, not dense observations.',
                embedding_dim=576,difference_dim=45,precision='float32',
                prepare_code_sha256=sha(HERE/'prepare_data.py'))


def fingerprint(video,cfg):
    # Deliberately exclude labels and split: features depend only on media and extraction.
    obj=dict(media_sha256=video['id'],extractor=cfg,sampling_hz=1,resolution=[224,224],
             recorded_crop_xywh=video['crop_xywh'],crop_application='already applied in verified clip; no second crop')
    return digest(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()),obj


def validate_npz(path, expected_fp):
    with np.load(path,allow_pickle=False) as n:
        assert str(n['fingerprint'].item())==expected_fp,'cache fingerprint mismatch'
        t=n['timestamps_s'];count=len(t)
        assert t.dtype==np.float64 and count>0 and (np.diff(t)>0).all()
        for key,dim in [('embedding',576),('difference',45)]:
            assert n[key].shape==(count,dim) and n[key].dtype==np.float32
            assert np.isfinite(n[key]).all()
        for key in ['embedding_valid','difference_valid']:
            assert n[key].shape==(count,) and n[key].dtype==bool
        assert n['embedding_valid'].all()
        assert not n['difference_valid'][0] and n['difference_valid'][1:].all()
        support=n['support_intervals_s']
        assert support.dtype==np.float64 and support.shape==(count,2)
        np.testing.assert_array_equal(support[:,1],t)
        np.testing.assert_array_equal(support[:,0],np.r_[t[0],t[:-1]])
        return count


def extract(device='cuda',limit=None,stream=False):
    started=time.perf_counter()
    dataset_path=HERE/'data/dataset.json'
    if dataset_path.exists():
        dataset=json.loads(dataset_path.read_text(encoding='utf-8'))
    else:
        assert stream,'Run media preparation first, or use --stream for selected verified LFS objects'
        frozen=json.loads((HERE/'data/selection.json').read_text(encoding='utf-8'))
        dataset=dict(videos=[dict(v,id=v['clip_sha256'],feature_path=f'features/{v["clip_sha256"]}.npz',
                                  media_path=f'data/media/{v["clip_sha256"]}.mp4') for v in frozen['clips']])
    cfg=config()
    out=HERE/'features';out.mkdir(parents=True,exist_ok=True)
    atomic_json(out/'extractor.json',cfg)
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark=False
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.allow_tf32=False
    torch.manual_seed(0)
    model=mobilenet_v3_small(weights=None)
    model.load_state_dict(torch.load(WEIGHTS,map_location='cpu',weights_only=True))
    model=nn.Sequential(model.features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).to(device).eval().requires_grad_(False)
    mean=torch.tensor([.485,.456,.406],device=device)[None,:,None,None]
    std=torch.tensor([.229,.224,.225],device=device)[None,:,None,None]
    receipts=[]
    selected=dataset['videos'] if limit is None else dataset['videos'][:limit]
    remaining=list(selected)
    last_wait_log=0
    while remaining:
        if stream:
            available=[]
            for v in remaining:
                cid=v['id']
                src=ROOT/'.git/lfs/objects'/cid[:2]/cid[2:4]/cid
                if (HERE/v['media_path']).exists() or src.exists():
                    available.append(v)
            if not available:
                if time.perf_counter()-last_wait_log>30:
                    print(f'Waiting for selected LFS objects: {len(receipts)}/{len(selected)} features complete',flush=True)
                    last_wait_log=time.perf_counter()
                time.sleep(5)
                continue
            v=available[0]
        else:
            v=remaining[0]
        remaining.remove(v)
        index=len(receipts)
        begin=time.perf_counter()
        fp,fp_obj=fingerprint(v,cfg)
        target=HERE/v['feature_path'];receipt_path=target.with_suffix('.json')
        media=HERE/v['media_path']
        if not media.exists():
            cid=v['id'];src=ROOT/'.git/lfs/objects'/cid[:2]/cid[2:4]/cid
            assert sha(src)==cid,'LFS media SHA mismatch'
            media.parent.mkdir(parents=True,exist_ok=True)
            # Separate temp name from prepare_data.py; both copy identical verified bytes.
            temp_media=media.with_suffix('.extract.tmp')
            shutil.copyfile(src,temp_media)
            os.replace(temp_media,media)
        assert sha(media)==v['id'],'media changed since preparation'
        if target.exists():
            # A stale cache is an error, never silently reused/overwritten.
            count=validate_npz(target,fp)
            old=json.loads(receipt_path.read_text(encoding='utf-8'))
            assert old['npz_sha256']==sha(target) and old['fingerprint']==fp
            receipts.append(old)
            print(f'{index+1}/{len(selected)} cache verified {v["id"]} T={count}',flush=True)
            continue
        frames,timestamps,decode_s,command=decode(media)
        assert timestamps[0]>=0 and timestamps[-1]<v['duration_s']+.1
        differences,valid=spatial_difference(frames)
        values=[]
        gpu_start=time.perf_counter()
        with torch.inference_mode():
            for offset in range(0,len(frames),64):
                batch=torch.from_numpy(frames[offset:offset+64].copy()).permute(0,3,1,2).to(device).float()/255
                values.append(model((batch-mean)/std).cpu().numpy().astype(np.float32))
        embeddings=np.concatenate(values)
        gpu_s=time.perf_counter()-gpu_start
        support=np.column_stack([np.r_[timestamps[0],timestamps[:-1]],timestamps]).astype(np.float64)
        temp=target.with_suffix('.npz.tmp')
        with temp.open('wb') as f:
            np.savez_compressed(f,timestamps_s=timestamps,embedding=embeddings,difference=differences,
                                embedding_valid=np.ones(len(frames),dtype=bool),difference_valid=valid,
                                support_intervals_s=support,fingerprint=np.array(fp))
        validate_npz(temp,fp)
        os.replace(temp,target)
        receipt=dict(id=v['id'],fingerprint=fp,fingerprint_inputs=fp_obj,npz_sha256=sha(target),
                     samples=len(timestamps),first_timestamp_s=float(timestamps[0]),last_timestamp_s=float(timestamps[-1]),
                     max_bucket_offset_s=float(np.max(timestamps-np.floor(timestamps))),
                     decode_s=decode_s,embedding_s=gpu_s,total_s=time.perf_counter()-begin,
                     device=device,decode_command=command)
        atomic_json(receipt_path,receipt);receipts.append(receipt)
        atomic_json(out/'status.json',dict(status='EXTRACTING',completed=len(receipts),total=len(dataset['videos']),
                                          elapsed_s=time.perf_counter()-started,last_id=v['id']))
        print(f'{index+1}/{len(selected)} extracted {v["id"]} T={len(timestamps)} seconds={receipt["total_s"]:.2f}',flush=True)
        del frames
    if limit is not None:
        return
    if stream:
        # Metadata preparer writes dataset.json only after every media SHA and annotation passed.
        while not dataset_path.exists():
            print('All features complete; waiting for full preparation metadata',flush=True)
            time.sleep(5)
        dataset=json.loads(dataset_path.read_text(encoding='utf-8'))
        assert len(dataset['videos'])==len(receipts)==65
    summary=dict(status='READY',clips=len(receipts),samples=sum(r['samples'] for r in receipts),
                 decode_s=sum(r['decode_s'] for r in receipts),embedding_s=sum(r['embedding_s'] for r in receipts),
                 elapsed_s=time.perf_counter()-started,extractor_sha256=sha(out/'extractor.json'),
                 feature_manifest={r['id']:dict(npz_sha256=r['npz_sha256'],fingerprint=r['fingerprint'],samples=r['samples']) for r in receipts})
    atomic_json(out/'manifest.json',summary)
    dataset['preparation_status']='READY'
    dataset['feature_manifest_sha256']=sha(out/'manifest.json')
    dataset['extractor_config_sha256']=sha(out/'extractor.json')
    for v in dataset['videos']:
        r=next(r for r in receipts if r['id']==v['id'])
        v['feature_sha256']=r['npz_sha256'];v['feature_fingerprint']=r['fingerprint'];v['sample_count']=r['samples']
    atomic_json(dataset_path,dataset)
    atomic_json(out/'status.json',dict(status='READY',completed=len(receipts),samples=summary['samples'],
                                      dataset_sha256=sha(dataset_path),elapsed_s=summary['elapsed_s']))
    print(json.dumps(dict(summary,feature_manifest='features/manifest.json',dataset_sha256=sha(dataset_path)),indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--device',default='cuda');parser.add_argument('--limit',type=int)
    parser.add_argument('--stream',action='store_true',help='Extract each selected object as its verified LFS bytes arrive')
    args=parser.parse_args()
    extract(args.device,args.limit,args.stream)
