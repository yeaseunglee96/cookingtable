"""Local spatial pooling from existing DINO descriptors;no encoder or label input."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from tile_content_features import unit
from activity_profile_features import normalize_activity,temporal_profiles

CENTER=np.array([5,6,9,10]);OUTER=np.array([i for i in range(16) if i not in CENTER])


def pool_regions(cost):
    cost=np.asarray(cost,np.float64);assert cost.shape[-1]==16 and np.isfinite(cost).all() and np.all((cost>=0)&(cost<=2))
    center=cost[...,CENTER].mean(axis=-1);top=np.partition(cost,12,axis=-1)[...,12:].mean(axis=-1)
    contrast=np.maximum(0,center-cost[...,OUTER].mean(axis=-1))
    return np.stack([center,top,contrast],axis=-1)


def local_costs(tiles,window_s,gap_s,zero_tolerance=1e-12):
    x=unit(tiles);n,k,d=x.shape;assert k==16
    w=round(window_s*2);half=round(gap_s);assert w>=1 and gap_s in [0,1]
    indices=np.arange(w+half,n-w-half+1);assert len(indices)>0
    sums=np.concatenate([np.zeros((1,k,d)),np.cumsum(x,axis=0)],axis=0)
    left=unit((sums[indices-half]-sums[indices-half-w])/w);right=unit((sums[indices+half+w]-sums[indices+half])/w)
    cost=np.clip(1-np.einsum('nkd,nkd->nk',left,right),0,2);cost[cost<=zero_tolerance]=0
    result=np.zeros((n,k));result[indices]=cost;valid=np.zeros(n,bool);valid[indices]=True
    return result,valid


def main(cache_id=None):
    cfgpath=HERE/'config_local_tiles.json';cfg=json.loads(cfgpath.read_text());cache_id=cache_id or cfg['cache_id']
    assert cfg['center_indices']==CENTER.tolist() and cfg['top_k']==4
    source=HERE/'feature_sets'/cfg['source_feature_set'];grid=HERE/'feature_sets'/cfg['time_grid_feature_set']
    baseline=HERE/'feature_sets'/cfg['baseline_feature_set'];baseline_guard=json.loads((baseline/'publication_validation.json').read_text());assert baseline_guard['status']=='passed'
    assert all(sha(baseline/n)==v for n,v in baseline_guard['hashes'].items())
    old_receipts=json.loads((baseline/'receipts.json').read_text())
    assert json.loads((source/'independent_cache_validation.json').read_text())['status']=='passed'
    assert json.loads((grid/'independent_cache_validation.json').read_text())['status']=='passed'
    sources=json.loads((source/'receipts.json').read_text());grids=json.loads((grid/'receipts.json').read_text());items=json.loads((grid/'protocol.json').read_text())['inputs']
    assert len(items)==len(sources)==len(grids)==32 and {i['id'] for i in items}==set(sources)==set(grids)
    out=HERE/'feature_sets'/cache_id;out.mkdir(exist_ok=False);(out/'features').mkdir();start=time.perf_counter()
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  dependencies={n:sha(HERE/n) for n in ['activity_profile_features.py','tile_content_features.py','search.py']},config=cfg,config_sha256=sha(cfgpath),inputs=items,
                  source_hashes={folder.name:{n:sha(folder/n) for n in ['protocol.json','receipts.json','independent_cache_validation.json']} for folder in [source,grid,baseline]},
                  source_fps=2,output_fps=4,numpy=np.__version__,threads=2,distance_dtype='float64',output_profile_dtype='float32',
                  methods=['published all16 same-position mean control','center4 same-position mean','largest4 same-position mean','positive center4 mean minus outer12 mean'],
                  scope='Unlabeled local pooling of globally contextual DINO descriptors,not pan detection or isolated-object semantics. Fixed center indices5,6,9,10;top4 across16;positive center-minus-outer12. Published fixed4 arrays copied exactly. Full future windows;4fps interpolation adds no observations. No label input,new decoding/flow/model calls,training or paid calls.',
                  new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0)
    dump(out/'protocol.json',protocol);receipts={};source_frames=output_frames=valid_comparisons=0;maximum_full_mean_error=0.
    try:
        with threadpool_limits(limits=2):
            for item in items:
                vid=item['id'];sr=sources[vid];gr=grids[vid];assert sha(ROOT/sr['source'])==sr['sha256'] and sha(ROOT/gr['source'])==gr['sha256']
                assert sr['original_video_sha256']==item['video_sha256']
                with np.load(ROOT/sr['source']) as f:tiles=f['dino_tiles'].copy();native=f['times'].copy()
                with np.load(ROOT/gr['source']) as f:times=f['times'].copy()
                assert tiles.shape==(len(native),16,768) and np.array_equal(native,np.arange(len(native))/2) and np.array_equal(times,np.arange(len(times))/4)
                old_record=old_receipts[vid];assert sha(ROOT/old_record['source'])==old_record['sha256']
                with np.load(ROOT/old_record['source']) as f:old={k:f[k].copy() for k in f.files}
                raw=[];masks=[];regional=[]
                for spec in cfg['comparisons']:
                    cost,valid=local_costs(tiles,spec['window_s'],spec['gap_s'],cfg['cost_zero_tolerance']);index=len(raw);assert np.array_equal(valid,old['valid_comparisons'][:,index])
                    error=float(np.max(abs(cost.mean(axis=1)-old['scores_2fps'][:,index,0])));assert error<=cfg['independent_raw_tolerance'];maximum_full_mean_error=max(maximum_full_mean_error,error)
                    raw.append(np.column_stack([old['scores_2fps'][:,index,0],pool_regions(cost)]));masks.append(valid);regional.append(cost)
                raw=np.stack(raw,axis=1);masks=np.stack(masks,axis=1);regional=np.stack(regional,axis=1)
                arrays=dict(times=times,source_times=native,scores_2fps=raw,valid_comparisons=masks,tile_costs_2fps=regional);normalization={}
                for index,name in enumerate(cfg['representations']):
                    channels=np.column_stack([np.interp(times,native,raw[:,j,index]) for j in range(4)])
                    values,normalization[name]=normalize_activity(channels)
                    if name=='fixed4':
                        np.testing.assert_array_equal(values,old[name]);values=old[name];normalization[name]=old_record['normalization'][name]
                    arrays[name]=values
                    for window in cfg['profile_windows_s']:
                        arrays[f'{name}_w{window}']=old[f'{name}_w{window}'] if name=='fixed4' else temporal_profiles(times,values,window)
                target=out/'features'/(vid+'.npz');np.savez_compressed(target,**arrays)
                receipts[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),source_tile_sha256=sr['sha256'],source_grid_sha256=gr['sha256'],source_samples=len(native),samples=len(times),valid_comparisons=int(masks.sum()),source_baseline_sha256=old_record['sha256'],normalization=normalization,
                                   output_array_sha256={k:hashlib.sha256(v.tobytes()).hexdigest() for k,v in arrays.items()},new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0)
                source_frames+=len(native);output_frames+=len(times);valid_comparisons+=int(masks.sum());dump(out/'receipts.json',receipts)
                print(json.dumps(dict(event='local_tiles_prepared',video_id=vid,completed=len(receipts),source_samples=source_frames,valid_comparisons=valid_comparisons)),flush=True)
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and sha(cfgpath)==protocol['config_sha256']
        assert all(sha(HERE/n)==v for n,v in protocol['dependencies'].items()) and all(sha(folder/n)==v for folder in [source,grid,baseline] for n,v in protocol['source_hashes'][folder.name].items())
        assert source_frames==17762 and output_frames==35524 and len(receipts)==32
        dump(out/'validation.json',dict(status='passed',videos=32,source_samples=source_frames,output_samples=output_frames,valid_comparisons=valid_comparisons,derived_profile_arrays=256,exact_baseline_profile_arrays=64,maximum_full_mean_error=maximum_full_mean_error,source_unchanged=True,inputs_unchanged=True,elapsed_seconds=time.perf_counter()-start,new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0,scope='Producer feature validation only;independent local cost/pooling/normalization/profile audit remains separate. No segmentation result.'))
    except Exception as error:
        dump(out/'failure.json',dict(status='failed',exception_type=type(error).__name__,message=str(error),completed_videos=len(receipts),source_samples=source_frames,paid_calls=0));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cache-id');args=parser.parse_args();main(args.cache_id)
