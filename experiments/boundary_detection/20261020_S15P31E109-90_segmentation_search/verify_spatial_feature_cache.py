"""Reopen serialized spatial caches and verify pinned provenance, no inference."""
import argparse
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import platform
import subprocess
import time
import numpy as np
from search import HERE,ROOT,SNAPSHOT,sha,dump


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def stable_receipts(folder,partial):
    for _ in range(30):
        try:
            receipts=read(folder/'receipts.json');usage=read(folder/'usage_receipt.json')
            coherent=len(receipts)==usage['completed_videos'] and sum(r['samples'] for r in receipts.values())==usage['image_frames']
            if coherent and (partial or usage['status']=='complete'):return receipts,usage
        except (OSError,json.JSONDecodeError):pass
        time.sleep(.1)
    raise RuntimeError('No coherent receipt/usage snapshot; do not restart extraction')


def verify(partial):
    folder=HERE/'feature_sets/20261020_dino_spatial_tiles_2fps_v1'
    protocol=read(folder/'protocol.json');receipts,usage=stable_receipts(folder,partial)
    items={i['id']:i for i in protocol['inputs']};assert len(items)==32
    if not partial:
        validation=read(folder/'validation.json');assert validation['status']=='passed' and validation['videos']==32 and set(receipts)==set(items)
    assert receipts and set(receipts)<=set(items)
    target=folder/(f'independent_cache_validation_partial_{len(receipts):02d}.json' if partial else 'independent_cache_validation.json')
    assert not target.exists(),'Preserve the existing verification receipt'
    prior=HERE/'feature_sets/20261020_local_clip_dino_2fps';old=read(prior/'receipts.json');old_protocol=read(prior/'protocol.json')
    weight=protocol['weight'];pinned='d73036b56966966d07975d696bde331762f37297e2f095de8cea0040c3aa0841'
    assert weight['sha256']==pinned and weight['snapshot_revision']=='f9e44c814b77203eaa57a6bdbbd535f21ede1415'
    assert sha(Path(weight['local_path']))==pinned
    assert protocol['repository']=='facebook/dinov2-base' and protocol['thinking_level'] is None
    assert protocol['sample_fps']==2 and protocol['batch_size']==16 and protocol['device']=='cpu' and protocol['inference_dtype']=='float32'
    assert protocol['processor']==old_protocol['dino_preprocessing']
    labels={i['id']:i for i in read(SNAPSHOT/'protocol.json')['inputs']};checks=[]
    for vid,r in receipts.items():
        path=ROOT/r['source'];assert path.resolve()==(folder/'features'/(vid+'.npz')).resolve()
        assert sha(path)==r['sha256'];assert sha(ROOT/old[vid]['source'])==old[vid]['sha256']==r['prior_global_cache_sha256']
        assert r['original_video_sha256']==items[vid]['video_sha256']
        assert r['model']=='facebook/dinov2-base' and r['weight_sha256']==pinned and r['thinking_level'] is None and r['paid_api_calls']==0
        assert sha(ROOT/labels[vid]['label'])==labels[vid]['label_sha256']
        with np.load(path) as loaded:
            assert set(loaded.files)=={'times','dino_tiles','dino_mean'}
            times=loaded['times'];tiles=loaded['dino_tiles'];mean=loaded['dino_mean']
        with np.load(ROOT/old[vid]['source']) as loaded:previous=loaded['dino_mean'];previous_times=loaded['times']
        n=r['samples'];assert n==len(times) and list(tiles.shape)==r['tile_shape']==[n,16,768] and mean.shape==(n,768)
        assert tiles.dtype==np.float16 and mean.dtype==np.float32
        assert np.array_equal(times,np.arange(n)/2) and np.array_equal(times,previous_times)
        assert np.isfinite(tiles).all() and np.isfinite(mean).all()
        error=float(np.max(np.abs(mean-previous)));norm_error=float(np.max(np.abs(np.linalg.norm(tiles.astype(np.float32),axis=-1)-1)))
        assert error<1e-4 and norm_error<.001
        assert np.max(np.abs(np.linalg.norm(mean,axis=1)-1))<2e-5
        assert r['batches']==math.ceil(n/16)
        checks.append(dict(video_id=vid,samples=n,batches=r['batches'],cache_sha256=r['sha256'],max_global_abs_error=error,max_serialized_tile_norm_error=norm_error))
    assert usage['paid_api_calls']==0 and usage['batch_forward_calls']==sum(r['batches'] for r in receipts.values())
    if not partial:
        assert validation['new_dino_image_frames']==sum(r['samples'] for r in receipts.values()) and validation['batch_forward_calls']==usage['batch_forward_calls']
    result=dict(status='partial_cache_checks_passed_not_full_completion' if partial else 'passed',created_utc=datetime.now(timezone.utc).isoformat(),
                videos_checked=len(checks),expected_videos=32,source_protocol_sha256=sha(folder/'protocol.json'),weight_sha256=pinned,
                receipt_snapshot=receipts,usage_snapshot=usage,checks=checks,
                source_code_sha256=sha(Path(__file__)),code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                numpy=np.__version__,python=platform.python_version(),model_calls=0,paid_calls=0,
                scope='Reopened serialized bytes, array shapes/dtypes, timestamps, normalization, pinned weight, processor, old global cache consistency, usage counts and frozen-label hashes. Does not independently rerun DINO or prove segmentation accuracy.')
    dump(target,result)
    print(json.dumps(dict(status=result['status'],videos_checked=len(checks),frames=usage['image_frames'],batches=usage['batch_forward_calls'],max_global_error=max(r['max_global_abs_error'] for r in checks),receipt=target.name)))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--partial',action='store_true');verify(p.parse_args().partial)
