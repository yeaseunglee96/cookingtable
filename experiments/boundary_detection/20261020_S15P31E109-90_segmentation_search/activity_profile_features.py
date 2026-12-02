"""Unlabeled temporal activity motifs from existing 4fps flow/2fps classic caches."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump


def normalize_activity(raw):
    raw=np.asarray(raw,dtype=np.float64)
    assert raw.ndim==2 and len(raw)>0 and np.isfinite(raw).all() and np.all(raw>=0)
    q95=np.quantile(raw,.95,axis=0);maximum=raw.max(axis=0)
    scale=np.maximum(np.maximum(q95,maximum/100),1e-12)
    # A short rare burst must survive even when 95% of the channel is zero.
    normalized=np.clip(raw/scale,0,1).astype(np.float32)
    return normalized,dict(q95=q95.tolist(),maximum=maximum.tolist(),scale=scale.tolist(),
        relative_scale_floor_used=(maximum/100>q95).tolist(),zero_channels=(maximum==0).tolist())


def activity_channels(flow_times,flow,classic_times,hsv,center_motion):
    flow=np.asarray(flow,dtype=np.float64)
    assert flow.shape==(len(flow_times),16,7)
    speed=np.partition(flow[:,:,0],12,axis=1)[:,12:].mean(axis=1)
    area=np.partition(flow[:,:,5],12,axis=1)[:,12:].mean(axis=1)
    raw=np.c_[speed,area,np.interp(flow_times,classic_times,center_motion),np.interp(flow_times,classic_times,hsv)]
    return normalize_activity(raw)


def temporal_profiles(times,activity,window):
    times=np.asarray(times,float);activity=np.asarray(activity,np.float32)
    assert activity.shape==(len(times),4) and len(times)>1 and np.all(np.diff(times)>0)
    assert window in [2,4]
    offsets=np.linspace(-window,window,17)
    # Time-major ordering:17 lags x4 channels. Retain absolute activity levels.
    result=np.stack([np.column_stack([np.interp(times+offset,times,activity[:,channel]) for channel in range(4)]) for offset in offsets],axis=1)
    return result.reshape(len(times),68).astype(np.float32)


def main(cache_id):
    flow_folder=HERE/'feature_sets/20261020_flow_4fps_v1'
    assert json.loads((flow_folder/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    inputs=json.loads((flow_folder/'protocol.json').read_text(encoding='utf-8'))['inputs']
    flows=json.loads((flow_folder/'receipts.json').read_text(encoding='utf-8'))
    classics=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'));assert len(inputs)==len(flows)==len(classics)==32
    out=HERE/'feature_sets'/cache_id;out.mkdir(exist_ok=False);(out/'features').mkdir()
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        execution_source_sha256=sha(Path(__file__)),search_source_sha256=sha(HERE/'search.py'),classic_signal_source_sha256=sha(base.__file__),flow_feature_set=flow_folder.name,
        flow_protocol_sha256=sha(flow_folder/'protocol.json'),flow_receipts_sha256=sha(flow_folder/'receipts.json'),classic_receipts_sha256=sha(SNAPSHOT/'feature_receipts.json'),
        inputs=inputs,fps=4,channels=['top4 residual flow speed','top4 moving-area fraction','interpolated2fps center motion','interpolated2fps full HSV difference'],
        normalization='Each unlabeled video/channel:clip(raw/max(q95,max/100,1e-12),0,1). No fit to labels or other videos.',
        windows_s=[2,4],lags_per_profile=17,profile_dimensions=68,edge_policy='Clamp interpolation to first/last activity value;training exemplars must later require full windows.',
        scope='Offline cache preparation only,not a detector benchmark. No labels,decoder,encoder,flow recomputation,training or API. Future frames allowed;2fps interpolation adds no new visual evidence.',
        numpy=np.__version__,new_encoder_forwards=0,new_flow_frames=0,paid_calls=0)
    dump(out/'protocol.json',protocol);receipts={};start=time.perf_counter()
    try:
        for item in inputs:
            vid=item['id'];fr=flows[vid];cr=classics[vid]
            assert sha(ROOT/fr['source'])==fr['sha256'] and sha(ROOT/cr['source'])==cr['sha256']
            assert fr['video_sha256']==item['video_sha256']
            with np.load(ROOT/fr['source']) as cache:times=cache['times'].copy();flow=cache['flow'].copy()
            with np.load(ROOT/cr['source']) as cache:classic={key:cache[key].copy() for key in cache.files}
            assert np.array_equal(times,np.arange(len(times))/4) and np.array_equal(classic['times'],np.arange(len(classic['times']))/2)
            activity,normalization=activity_channels(times,flow,classic['times'],base.signals(classic)['hsv_full'],classic['center_motion'])
            arrays=dict(times=times,activity=activity,profile_w2=temporal_profiles(times,activity,2),profile_w4=temporal_profiles(times,activity,4))
            assert all(np.isfinite(value).all() for value in arrays.values())
            target=out/'features'/(vid+'.npz');np.savez_compressed(target,**arrays)
            receipts[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(times),
                source_flow_sha256=fr['sha256'],source_classic_sha256=cr['sha256'],normalization=normalization,
                output_array_sha256={key:hashlib.sha256(value.tobytes()).hexdigest() for key,value in arrays.items()},
                new_encoder_forwards=0,new_flow_frames=0,paid_calls=0)
            dump(out/'receipts.json',receipts)
            print(json.dumps(dict(event='activity_profiles_prepared',video=vid,completed=len(receipts),frames=len(times))),flush=True)
        assert sha(Path(__file__))==protocol['execution_source_sha256']
        assert sha(HERE/'search.py')==protocol['search_source_sha256'] and sha(base.__file__)==protocol['classic_signal_source_sha256']
        dump(out/'validation.json',dict(status='passed',videos=32,derived_activity_grid_frames=sum(r['samples'] for r in receipts.values()),
            new_encoder_forwards=0,new_flow_frames=0,paid_calls=0,elapsed_seconds=time.perf_counter()-start,
            scope='Producer input hashes,time grids,shape and finite-value checks. Independent formula verification required before benchmarking.'))
    except Exception as error:
        dump(out/'failure.json',dict(status='failed_partial_preparation_preserved',exception_type=type(error).__name__,message=str(error),completed_videos=len(receipts),new_encoder_forwards=0,new_flow_frames=0,paid_calls=0));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cache-id',required=True);main(parser.parse_args().cache_id)
