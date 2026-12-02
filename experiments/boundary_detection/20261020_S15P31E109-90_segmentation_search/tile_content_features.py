"""Unlabeled spatial-content change from already-approved frozen DINO tiles."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from scipy.optimize import linear_sum_assignment
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from activity_profile_features import normalize_activity,temporal_profiles


def unit(x):
    x=np.asarray(x,dtype=np.float64);norm=np.linalg.norm(x,axis=-1,keepdims=True)
    assert np.isfinite(x).all() and np.all(norm>1e-12)
    return x/norm


def reduce_cost(cost,zero_tolerance=1e-12):
    cost=np.clip(np.asarray(cost,dtype=np.float64),0,2);cost[cost<=zero_tolerance]=0
    k=len(cost);assert cost.shape==(k,k)
    rows,cols=linear_sum_assignment(cost);assert np.array_equal(rows,np.arange(k))
    scores=np.array([np.diag(cost).mean(),cost[rows,cols].mean(),.5*(cost.min(axis=0).mean()+cost.min(axis=1).mean())])
    return scores,cols.astype(np.int16)


def compare(tiles,window_s,gap_s,zero_tolerance=1e-12):
    x=unit(tiles);n,k,d=x.shape;w=round(window_s*2);half_gap=round(gap_s)
    assert w>=1 and gap_s in [0,1]
    indices=np.arange(w+half_gap,n-w-half_gap+1);assert len(indices)>0
    sums=np.concatenate([np.zeros((1,k,d)),np.cumsum(x,axis=0)],axis=0)
    left=unit((sums[indices-half_gap]-sums[indices-half_gap-w])/w)
    right=unit((sums[indices+half_gap+w]-sums[indices+half_gap])/w)
    scores=np.zeros((n,3));valid=np.zeros(n,bool);valid[indices]=True;assignments=np.full((n,k),-1,np.int16)
    for start in range(0,len(indices),64):
        costs=1-np.matmul(left[start:start+64],right[start:start+64].swapaxes(-1,-2))
        for offset,cost in enumerate(costs):
            index=indices[start+offset];scores[index],assignments[index]=reduce_cost(cost,zero_tolerance)
    return scores,valid,assignments


def main(cache_id=None):
    cfgpath=HERE/'config_tile_content.json';cfg=json.loads(cfgpath.read_text());cache_id=cache_id or cfg['cache_id']
    source=HERE/'feature_sets'/cfg['source_feature_set'];grid=HERE/'feature_sets'/cfg['time_grid_feature_set']
    assert json.loads((source/'independent_cache_validation.json').read_text())['status']=='passed'
    assert json.loads((grid/'independent_cache_validation.json').read_text())['status']=='passed'
    sources=json.loads((source/'receipts.json').read_text());grids=json.loads((grid/'receipts.json').read_text());items=json.loads((grid/'protocol.json').read_text())['inputs']
    assert len(items)==len(sources)==len(grids)==32 and {i['id'] for i in items}==set(sources)==set(grids)
    out=HERE/'feature_sets'/cache_id;out.mkdir(exist_ok=False);(out/'features').mkdir();start=time.perf_counter()
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  dependencies={n:sha(HERE/n) for n in ['activity_profile_features.py','search.py']},config=cfg,config_sha256=sha(cfgpath),inputs=items,
                  source_hashes={folder.name:{n:sha(folder/n) for n in ['protocol.json','receipts.json','independent_cache_validation.json']} for folder in [source,grid]},
                  source_fps=2,output_fps=4,numpy=np.__version__,threads=2,distance_dtype='float64',output_profile_dtype='float32',
                  methods=['mean same-position cosine cost','minimum mean bijective cosine cost','mean symmetric nearest cosine cost'],
                  scope='Unlabeled feature derivation only. Descriptor-list reordering invariance is not real-image translation invariance or verified object semantics. Full future windows;4fps interpolation adds no new observations. No label input,new decoding/flow/model calls,training or paid calls.',
                  new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0)
    dump(out/'protocol.json',protocol);receipts={};source_frames=output_frames=assignments_checked=0
    try:
        with threadpool_limits(limits=2):
            for item in items:
                vid=item['id'];sr=sources[vid];gr=grids[vid];assert sha(ROOT/sr['source'])==sr['sha256'] and sha(ROOT/gr['source'])==gr['sha256']
                assert sr['original_video_sha256']==item['video_sha256']
                with np.load(ROOT/sr['source']) as f:tiles=f['dino_tiles'].copy();native=f['times'].copy()
                with np.load(ROOT/gr['source']) as f:times=f['times'].copy()
                assert tiles.shape==(len(native),16,768) and np.array_equal(native,np.arange(len(native))/2) and np.array_equal(times,np.arange(len(times))/4)
                raw=[];masks=[];permutations=[]
                for spec in cfg['comparisons']:
                    score,valid,assignment=compare(tiles,spec['window_s'],spec['gap_s'],cfg['cost_zero_tolerance']);raw.append(score);masks.append(valid);permutations.append(assignment)
                raw=np.stack(raw,axis=1);masks=np.stack(masks,axis=1);permutations=np.stack(permutations,axis=1)
                arrays=dict(times=times,source_times=native,scores_2fps=raw,valid_comparisons=masks,assignments=permutations);normalization={}
                for index,name in enumerate(cfg['representations']):
                    channels=np.column_stack([np.interp(times,native,raw[:,j,index]) for j in range(4)])
                    values,normalization[name]=normalize_activity(channels);arrays[name]=values
                    for window in cfg['profile_windows_s']:arrays[f'{name}_w{window}']=temporal_profiles(times,values,window)
                target=out/'features'/(vid+'.npz');np.savez_compressed(target,**arrays)
                receipts[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),source_tile_sha256=sr['sha256'],source_grid_sha256=gr['sha256'],source_samples=len(native),samples=len(times),valid_assignments=int(masks.sum()),normalization=normalization,
                                   output_array_sha256={k:hashlib.sha256(v.tobytes()).hexdigest() for k,v in arrays.items()},new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0)
                source_frames+=len(native);output_frames+=len(times);assignments_checked+=int(masks.sum());dump(out/'receipts.json',receipts)
                print(json.dumps(dict(event='tile_content_prepared',video_id=vid,completed=len(receipts),source_samples=source_frames,valid_assignments=assignments_checked)),flush=True)
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and sha(cfgpath)==protocol['config_sha256']
        assert all(sha(HERE/n)==v for n,v in protocol['dependencies'].items()) and all(sha(folder/n)==v for folder in [source,grid] for n,v in protocol['source_hashes'][folder.name].items())
        assert source_frames==17762 and output_frames==35524 and len(receipts)==32
        dump(out/'validation.json',dict(status='passed',videos=32,source_samples=source_frames,output_samples=output_frames,valid_assignments=assignments_checked,derived_profile_arrays=192,source_unchanged=True,inputs_unchanged=True,elapsed_seconds=time.perf_counter()-start,new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0,scope='Producer feature validation only;independent raw score/assignment/normalization/profile audit remains separate. No segmentation result.'))
    except Exception as error:
        dump(out/'failure.json',dict(status='failed',exception_type=type(error).__name__,message=str(error),completed_videos=len(receipts),source_samples=source_frames,paid_calls=0));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cache-id');args=parser.parse_args();main(args.cache_id)
