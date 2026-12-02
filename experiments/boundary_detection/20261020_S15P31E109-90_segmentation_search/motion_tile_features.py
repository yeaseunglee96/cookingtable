"""Fixed unlabeled pooling of cached frozen DINO tiles; no encoder forward."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump


def normalize_weights(weights):
    total=weights.sum(axis=-1,keepdims=True)
    fallback=total[...,0]<=1e-10
    weights=np.divide(weights,total,out=np.full_like(weights,1/weights.shape[-1]),where=total>1e-10)
    return weights,fallback


def pool_tiles(tiles,radius=2):
    tiles=np.asarray(tiles,dtype=np.float64)
    assert tiles.ndim==3 and len(tiles)>0 and radius>=1 and np.isfinite(tiles).all()
    tiles=tiles/np.maximum(np.linalg.norm(tiles,axis=-1,keepdims=True),1e-12)
    n,k,_=tiles.shape
    variance=np.mean(np.sum((tiles-tiles.mean(axis=0,keepdims=True))**2,axis=-1),axis=0)
    video_weights,video_fallback=normalize_weights(variance)
    idx=np.arange(n)
    motion=np.sum((tiles[np.minimum(n-1,idx+radius)]-tiles[np.maximum(0,idx-radius)])**2,axis=-1)
    motion_weights,motion_fallback=normalize_weights(motion)
    def unit(z):return (z/np.maximum(np.linalg.norm(z,axis=-1,keepdims=True),1e-12)).astype(np.float32)
    return dict(tile_uniform=unit(tiles.mean(axis=1)),
        tile_variance=unit(np.sum(tiles*video_weights[None,:,None],axis=1)),
        tile_motion=unit(np.sum(tiles*motion_weights[:,:,None],axis=1)),
        video_weights=video_weights.astype(np.float32),motion_weights=motion_weights.astype(np.float32),
        video_uniform_fallback=bool(video_fallback),motion_uniform_fallback_frames=int(motion_fallback.sum()))


def main(cache_id):
    source=HERE/'feature_sets/20261020_dino_spatial_tiles_2fps_v1'
    assert json.loads((source/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    assert json.loads((source/'independent_cache_validation.json').read_text(encoding='utf-8'))['videos_checked']==32
    inputs=json.loads((source/'protocol.json').read_text(encoding='utf-8'))['inputs']
    original=json.loads((source/'receipts.json').read_text(encoding='utf-8'));assert len(inputs)==len(original)==32
    out=HERE/'feature_sets'/cache_id;out.mkdir(exist_ok=False);(out/'features').mkdir()
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        execution_source_sha256=sha(Path(__file__)),source_feature_set=source.name,
        source_protocol_sha256=sha(source/'protocol.json'),source_receipts_sha256=sha(source/'receipts.json'),
        source_independent_validation_sha256=sha(source/'independent_cache_validation.json'),inputs=inputs,
        method='Renormalize frozen16x768 tiles. Uniform pool,per-video temporal-variance weighted pool,and +/-1s tile-displacement weighted pool. Normalize output vectors. Weights are deterministic functions of each unlabeled video,not fitted parameters.',
        sample_fps=2,motion_radius_frames=2,fallback='Uniform16-tile weights when total weight<=1e-10',
        scope='Offline per-video cache derivation,not a segmentation benchmark. No GT,other videos,new model architecture,training or encoder forward enters pooling.',
        numpy=np.__version__,model='same pinned facebook/dinov2-base cached tiles',new_encoder_forwards=0,paid_calls=0)
    dump(out/'protocol.json',protocol);receipts={};start=time.perf_counter()
    try:
        for item in inputs:
            vid=item['id'];record=original[vid];path=ROOT/record['source'];assert sha(path)==record['sha256']
            with np.load(path) as cache:
                times=cache['times'].copy();tiles=cache['dino_tiles'].copy()
                assert tiles.shape==(len(times),16,768)
                arrays=pool_tiles(tiles,2)
            fallback=dict(video_uniform_fallback=arrays.pop('video_uniform_fallback'),motion_uniform_fallback_frames=arrays.pop('motion_uniform_fallback_frames'))
            assert all(np.isfinite(a).all() for a in arrays.values())
            target=out/'features'/(vid+'.npz');np.savez_compressed(target,times=times,**arrays)
            receipts[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(times),
                source_tile_sha256=record['sha256'],vector_shape=[len(times),768],**fallback,
                effective_video_tiles=float(1/np.sum(arrays['video_weights'].astype(float)**2)),
                median_effective_motion_tiles=float(np.median(1/np.sum(arrays['motion_weights'].astype(float)**2,axis=1))),
                output_array_sha256={key:hashlib.sha256(value.tobytes()).hexdigest() for key,value in arrays.items()},new_encoder_forwards=0,paid_calls=0)
            dump(out/'receipts.json',receipts)
            print(json.dumps(dict(event='motion_tile_cache_derived',video=vid,completed=len(receipts),samples=len(times))),flush=True)
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and sha(source/'receipts.json')==protocol['source_receipts_sha256']
        validation=dict(status='passed',videos=32,derived_frames=sum(r['samples'] for r in receipts.values()),
            new_encoder_forwards=0,paid_calls=0,source_unchanged=True,elapsed_seconds=time.perf_counter()-start,
            scope='Producer shape/finiteness/hash checks only. Independent formula verification still required before benchmark use.')
        dump(out/'validation.json',validation);print(json.dumps(validation))
    except Exception as error:
        dump(out/'failure.json',dict(status='failed_partial_cache_preserved',exception_type=type(error).__name__,message=str(error),completed_videos=len(receipts),new_encoder_forwards=0,paid_calls=0))
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cache-id',required=True);main(parser.parse_args().cache_id)
