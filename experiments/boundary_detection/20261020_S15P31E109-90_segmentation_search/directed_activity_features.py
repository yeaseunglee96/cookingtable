"""Retain motion directions from existing flow;no labels or new model/flow calls."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,sha,dump
from activity_profile_features import normalize_activity


def directed_channels(flow):
    flow=np.asarray(flow,np.float64);assert flow.ndim==3 and flow.shape[1:]==(16,7)
    # Each positive/negative component is reduced separately;averaging signed
    # vectors first would cancel opposing local motion.
    components=[flow[:,:,3],flow[:,:,4],np.maximum(flow[:,:,1],0),np.maximum(-flow[:,:,1],0),np.maximum(flow[:,:,2],0),np.maximum(-flow[:,:,2],0)]
    return np.column_stack([np.partition(c,12,axis=1)[:,12:].mean(axis=1) for c in components])


def profiles(times,channels,window):
    assert window in [2,4] and channels.ndim==2 and len(channels)==len(times)
    offsets=np.linspace(-window,window,17)
    result=np.stack([np.column_stack([np.interp(times+offset,times,channels[:,j]) for j in range(channels.shape[1])]) for offset in offsets],axis=1)
    return result.reshape(len(times),17*channels.shape[1]).astype(np.float32)


def main(cache_id):
    flow_folder=HERE/'feature_sets/20261020_flow_4fps_v1';old_folder=HERE/'feature_sets/20261020_activity_profiles_4fps_v1'
    assert json.loads((flow_folder/'validation.json').read_text())['status']=='passed'
    assert json.loads((old_folder/'independent_cache_validation.json').read_text())['status']=='passed'
    inputs=json.loads((flow_folder/'protocol.json').read_text())['inputs'];flows=json.loads((flow_folder/'receipts.json').read_text());old=json.loads((old_folder/'receipts.json').read_text())
    assert len(inputs)==len(flows)==len(old)==32
    out=HERE/'feature_sets'/cache_id;out.mkdir(exist_ok=False);(out/'features').mkdir();start=time.perf_counter()
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),normalizer_source_sha256=sha(HERE/'activity_profile_features.py'),inputs=inputs,flow_feature_set=flow_folder.name,old_activity_feature_set=old_folder.name,input_receipts_sha256={flow_folder.name:sha(flow_folder/'receipts.json'),old_folder.name:sha(old_folder/'receipts.json')},fps=4,legacy_channels=4,additional_channels=['top4 outward radial speed','top4 inward radial speed','top4 positive vx','top4 negative vx','top4 positive vy','top4 negative vy'],representations={'radial6':6,'direction10':10},windows_s=[2,4],lags=17,normalization='Additional channels independently clip(raw/max(q95,max/100,1e-12),0,1);legacy4 channels unchanged.',scope='Unlabeled cache derivation only. Frame-center radial/frame-axis directions are not verified hand/object/robot motion. Offline future frames allowed,no new observations from interpolation.',new_model_forwards=0,new_flow_frames=0,paid_calls=0)
    dump(out/'protocol.json',protocol);receipts={}
    try:
        for item in inputs:
            vid=item['id'];fr=flows[vid];ar=old[vid];assert sha(ROOT/fr['source'])==fr['sha256'] and sha(ROOT/ar['source'])==ar['sha256']
            with np.load(ROOT/fr['source']) as cache:times=cache['times'].copy();flow=cache['flow'].copy()
            with np.load(ROOT/ar['source']) as cache:legacy=cache['activity'].copy();old_times=cache['times'].copy()
            np.testing.assert_array_equal(times,old_times);assert legacy.shape==(len(times),4)
            raw=directed_channels(flow);extra,normalization=normalize_activity(raw)
            radial=np.c_[legacy,extra[:,:2]];direction=np.c_[legacy,extra];arrays=dict(times=times,legacy_activity=legacy,directed_raw=raw,radial6=radial,direction10=direction)
            for name,channels in [('radial6',radial),('direction10',direction)]:
                for window in [2,4]:arrays[f'{name}_w{window}']=profiles(times,channels,window)
            assert all(np.isfinite(v).all() for v in arrays.values())
            f=out/'features'/(vid+'.npz');np.savez_compressed(f,**arrays)
            receipts[vid]=dict(source=f.relative_to(ROOT).as_posix(),sha256=sha(f),samples=len(times),source_flow_sha256=fr['sha256'],source_activity_sha256=ar['sha256'],normalization=normalization,array_hashes={k:hashlib.sha256(v.tobytes()).hexdigest() for k,v in arrays.items()},new_model_forwards=0,new_flow_frames=0,paid_calls=0)
            dump(out/'receipts.json',receipts);print(json.dumps(dict(event='directed_activity_prepared',completed=len(receipts),video=vid,frames=len(times))),flush=True)
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and sha(HERE/'activity_profile_features.py')==protocol['normalizer_source_sha256']
        dump(out/'validation.json',dict(status='passed',videos=32,frames=sum(r['samples'] for r in receipts.values()),elapsed_seconds=time.perf_counter()-start,new_model_forwards=0,new_flow_frames=0,paid_calls=0,scope='Cache generation only;independent formula verification required before benchmarking.'))
    except Exception as error:
        dump(out/'failure.json',dict(status='partial_failed_cache_preserved',completed=len(receipts),exception_type=type(error).__name__,message=str(error)));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cache-id',required=True);main(parser.parse_args().cache_id)
