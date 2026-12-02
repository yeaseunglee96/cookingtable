"""Approved fixed DINO feature extraction: retain spatial patch information.

No model training, paid API, downloads, label-dependent feature construction.
"""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import time
from datetime import datetime,timezone
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump


def spatial_pool(tokens):
    b,n,d=tokens.shape;side=math.isqrt(n)
    assert side*side==n and side%4==0, 'Unexpected pinned DINO patch grid'
    tile=tokens.reshape(b,4,side//4,4,side//4,d).mean(axis=(2,4)).reshape(b,16,d)
    tile/=np.maximum(np.linalg.norm(tile,axis=-1,keepdims=True),1e-12)
    mean=tokens.mean(axis=1);mean/=np.maximum(np.linalg.norm(mean,axis=-1,keepdims=True),1e-12)
    return tile,mean


def main(cache_id):
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch,transformers,cv2
    from transformers import AutoModel,AutoImageProcessor
    from PIL import Image
    torch.set_num_threads(8);torch.manual_seed(0)
    out=HERE/'feature_sets'/cache_id;out.mkdir(parents=True,exist_ok=False);(out/'features').mkdir()
    prior=HERE/'feature_sets/20261020_local_clip_dino_2fps'
    previous=json.loads((prior/'protocol.json').read_text(encoding='utf-8'))
    prior_receipts=json.loads((prior/'receipts.json').read_text(encoding='utf-8'))
    weight=next(r for r in previous['weights'] if 'dinov2' in r['repository_cache_name'])
    path=Path(weight['local_path']);assert path.exists() and sha(path)==weight['sha256']
    assert weight['snapshot_revision']=='f9e44c814b77203eaa57a6bdbbd535f21ede1415'
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    processor=AutoImageProcessor.from_pretrained(str(path.parent),local_files_only=True)
    model=AutoModel.from_pretrained(str(path.parent),local_files_only=True).eval()
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),authorization='User permitted free local CLIP/DINO feature extraction; no new trainable model.',
                  execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  repository='facebook/dinov2-base',weight=weight,thinking_level=None,device='cpu',threads=8,seed=0,batch_size=16,sample_fps=2,
                  torch=torch.__version__,transformers=transformers.__version__,processor=processor.to_dict(),
                  pooling='Patch token grid -> 4x4 spatial tiles, mean within each tile, L2 normalize each tile; also global normalized patch mean',
                  inference_dtype='float32',tile_cache_dtype='float16',global_cache_dtype='float32',
                  inputs=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in items],paid_api_calls=0,
                  notes=['Same pinned DINO and official image processor as preceding extraction. No encoder updates or new model architecture.',
                         'Decode fps=2:start_time=0, scale=320:-2:flags=area; CPU timing is not dedicated inference latency.',
                         'Compare full-video global means with existing SHA-verified feature caches to validate identical sampling and representation.',
                         'Patch mean vectors previously discarded local information. This is feature extraction, not a segmentation benchmark or semantic labeling.',
                         'Feature NPZ caches stay local; metadata, actual usage, failures and validations are version controlled.'])
    dump(out/'protocol.json',protocol);receipts={};total_frames=0;total_batches=0;started=time.perf_counter()
    dump(out/'receipts.json',receipts)
    try:
        for item in items:
            vid=item['id'];video=ROOT/item['video'];assert sha(video)==item['video_sha256']
            record=prior_receipts[vid];oldpath=ROOT/record['source'];assert sha(oldpath)==record['sha256']
            with np.load(oldpath) as cache:expected_mean=cache['dino_mean'].copy();expected_times=cache['times'].copy()
            cap=cv2.VideoCapture(str(video));width=320;height=round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)/cap.get(cv2.CAP_PROP_FRAME_WIDTH)*width/2)*2;cap.release()
            cmd=[base.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(video),'-vf','fps=2:start_time=0,scale=320:-2:flags=area','-f','rawvideo','-pix_fmt','rgb24','-']
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            tiles=[];means=[];batch=[];video_batches=0;video_start=time.perf_counter()
            def flush():
                nonlocal total_frames,total_batches,video_batches
                if not batch:return
                with torch.inference_mode():
                    inp=processor(images=batch,return_tensors='pt')
                    tokens=model(**inp).last_hidden_state[:,1:,:].float().numpy()
                    tile,mean=spatial_pool(tokens)
                assert np.isfinite(tile).all() and np.isfinite(mean).all()
                tiles.append(tile.astype(np.float16));means.append(mean)
                total_frames+=len(batch);total_batches+=1;video_batches+=1;batch.clear()
                if video_batches%8==0:print(json.dumps(dict(event='dino_spatial_progress',video_id=vid,video_frames=sum(len(t) for t in tiles),total_frames=total_frames,batches=total_batches,elapsed_seconds=time.perf_counter()-started)),flush=True)
            try:
                while True:
                    buf=proc.stdout.read(width*height*3)
                    if not buf:break
                    if len(buf)!=width*height*3:raise RuntimeError('Partial decoded frame')
                    batch.append(Image.fromarray(np.frombuffer(buf,np.uint8).reshape(height,width,3)))
                    if len(batch)==16:flush()
                flush();stderr=proc.stderr.read();code=proc.wait()
                if code:raise RuntimeError('ffmpeg decode failed: '+stderr.decode(errors='replace')[-1000:])
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
                proc.stdout.close();proc.stderr.close()
            tile=np.concatenate(tiles);mean=np.concatenate(means);times=np.arange(len(mean))/2
            assert mean.shape==expected_mean.shape and np.array_equal(times,expected_times)
            maxerr=float(np.max(np.abs(mean-expected_mean)));assert maxerr<1e-4,('Global representation mismatch',vid,maxerr)
            normerr=float(np.max(np.abs(np.linalg.norm(tile.astype(np.float32),axis=-1)-1)));assert normerr<.001
            target=out/'features'/(vid+'.npz');np.savez_compressed(target,dino_tiles=tile,dino_mean=mean,times=times)
            receipts[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(times),tile_shape=list(tile.shape),batches=video_batches,
                               elapsed_seconds=time.perf_counter()-video_start,prior_global_cache_sha256=record['sha256'],max_global_abs_error=maxerr,max_tile_unit_norm_error=normerr,
                               original_video_sha256=item['video_sha256'],model='facebook/dinov2-base',weight_sha256=weight['sha256'],thinking_level=None,paid_api_calls=0)
            dump(out/'receipts.json',receipts)
            dump(out/'usage_receipt.json',dict(status='in_progress',completed_videos=len(receipts),total_videos=len(items),image_frames=total_frames,batch_forward_calls=total_batches,elapsed_seconds=time.perf_counter()-started,paid_api_calls=0))
            print(json.dumps(dict(event='dino_spatial_video_done',video_id=vid,completed_videos=len(receipts),total_videos=len(items),frames=total_frames,batches=total_batches)),flush=True)
        assert sha(Path(__file__))==protocol['execution_source_sha256']
        assert sha(path)==weight['sha256']
        dump(out/'validation.json',dict(status='passed',videos=len(receipts),new_dino_image_frames=total_frames,batch_forward_calls=total_batches,global_cache_consistency=True,unit_tile_norms=True,source_unchanged=True,weight_unchanged=True,paid_api_calls=0,elapsed_seconds=time.perf_counter()-started))
        dump(out/'usage_receipt.json',dict(status='complete',completed_videos=len(receipts),total_videos=len(items),image_frames=total_frames,batch_forward_calls=total_batches,elapsed_seconds=time.perf_counter()-started,paid_api_calls=0))
    except Exception as error:
        dump(out/'failure.json',dict(status='failed',exception_type=type(error).__name__,message=str(error),completed_videos=len(receipts),image_frames=total_frames,batch_forward_calls=total_batches,paid_api_calls=0))
        raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache-id',required=True);main(p.parse_args().cache_id)
