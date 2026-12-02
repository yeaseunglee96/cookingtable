"""Direct source-window costs,scalar local pooling and full profile audit."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump


def normalized(x):
    x=np.asarray(x,np.float64);norm=np.sqrt(np.add.reduce(x*x,axis=-1,keepdims=True));assert np.all(norm>1e-12)
    return x/norm


def main(cache_id):
    folder=HERE/'feature_sets'/cache_id;target=folder/'independent_cache_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];records=json.loads((folder/'receipts.json').read_text())
    assert len(records)==32 and json.loads((folder/'validation.json').read_text())['status']=='passed'
    assert sha(HERE/'local_tile_features.py')==protocol['execution_source_sha256'] and sha(HERE/'config_local_tiles.json')==protocol['config_sha256']
    assert all(sha(HERE/n)==v for n,v in protocol['dependencies'].items())
    for parent,hashes in protocol['source_hashes'].items():assert all(sha(HERE/'feature_sets'/parent/n)==v for n,v in hashes.items())
    parents={key:json.loads((HERE/'feature_sets'/cfg[key]/'receipts.json').read_text()) for key in ['source_feature_set','time_grid_feature_set','baseline_feature_set']}
    maximum_cost=maximum_pool=maximum_channel=maximum_profile=0.;valid_count=profiles=baseline_arrays=source_frames=output_frames=0
    for vid,r in records.items():
        assert sha(ROOT/r['source'])==r['sha256']
        for key,field in [('source_feature_set','source_tile_sha256'),('time_grid_feature_set','source_grid_sha256'),('baseline_feature_set','source_baseline_sha256')]:
            parent=parents[key][vid];assert sha(ROOT/parent['source'])==r[field]==parent['sha256']
        with np.load(ROOT/r['source']) as f:data={k:f[k].copy() for k in f.files}
        with np.load(ROOT/parents['source_feature_set'][vid]['source']) as f:x=normalized(f['dino_tiles']);native=f['times'].copy()
        with np.load(ROOT/parents['time_grid_feature_set'][vid]['source']) as f:times=f['times'].copy()
        with np.load(ROOT/parents['baseline_feature_set'][vid]['source']) as f:old={k:f[k].copy() for k in f.files}
        assert np.array_equal(native,data['source_times']) and np.array_equal(times,data['times']) and np.array_equal(native,np.arange(len(native))/2) and np.array_equal(times,np.arange(len(times))/4)
        for name,value in data.items():assert hashlib.sha256(value.tobytes()).hexdigest()==r['output_array_sha256'][name]
        for comparison,spec in enumerate(cfg['comparisons']):
            w=int(spec['window_s']*2);half=int(spec['gap_s']);indices=np.arange(w+half,len(x)-w-half+1);mask=np.zeros(len(x),bool);mask[indices]=True
            assert np.array_equal(data['valid_comparisons'][:,comparison],mask) and np.all(data['tile_costs_2fps'][~mask,comparison]==0)
            for start in range(0,len(indices),64):
                batch=indices[start:start+64];left=normalized(np.stack([np.add.reduce(x[t-half-w:t-half],axis=0)/w for t in batch]));right=normalized(np.stack([np.add.reduce(x[t+half:t+half+w],axis=0)/w for t in batch]))
                costs=np.clip(1-np.add.reduce(left*right,axis=-1),0,2);costs[costs<=cfg['cost_zero_tolerance']]=0
                error=float(np.max(abs(costs-data['tile_costs_2fps'][batch,comparison])));assert error<=1e-9;maximum_cost=max(maximum_cost,error)
            costs=data['tile_costs_2fps'][:,comparison];assert np.isfinite(costs).all() and np.all((costs>=0)&(costs<=2))
            center=(costs[:,5]+costs[:,6]+costs[:,9]+costs[:,10])/4
            top=np.add.reduce(np.sort(costs,axis=1)[:,-4:],axis=1)/4
            outer=np.add.reduce(costs[:,[0,1,2,3,4,7,8,11,12,13,14,15]],axis=1)/12
            expected=np.column_stack([old['scores_2fps'][:,comparison,0],center,top,np.maximum(center-outer,0)])
            error=float(np.max(abs(expected-data['scores_2fps'][:,comparison])));assert error<=1e-14;maximum_pool=max(maximum_pool,error)
            assert np.max(abs(costs.mean(axis=1)-expected[:,0]))<=1e-9 and np.all(top+1e-14>=costs.mean(axis=1))
            valid_count+=int(mask.sum())
        for index,name in enumerate(cfg['representations']):
            raw=np.stack([np.interp(times,native,data['scores_2fps'][:,j,index]) for j in range(4)],axis=1)
            ordered=np.sort(raw,axis=0);position=(len(raw)-1)*.95;lo=int(np.floor(position));hi=int(np.ceil(position));q95=ordered[lo]+(position-lo)*(ordered[hi]-ordered[lo]);scale=np.maximum(np.maximum(q95,raw.max(axis=0)/100),1e-12)
            np.testing.assert_allclose(scale,r['normalization'][name]['scale'],rtol=1e-12,atol=1e-12)
            values=np.minimum(1,np.maximum(0,raw/scale)).astype(np.float32);error=float(np.max(abs(values-data[name])));assert error<=1e-7;maximum_channel=max(maximum_channel,error)
            if name=='fixed4':np.testing.assert_array_equal(data[name],old[name]);baseline_arrays+=1
            for window in cfg['profile_windows_s']:
                expected=np.empty((len(times),17,4),np.float32)
                for lag in range(17):
                    for channel in range(4):expected[:,lag,channel]=np.interp(times-window+lag*(2*window/16),times,values[:,channel])
                error=float(np.max(abs(expected.reshape(len(times),68)-data[f'{name}_w{window}'])));assert error<=1e-7;maximum_profile=max(maximum_profile,error);profiles+=1
                if name=='fixed4':np.testing.assert_array_equal(data[f'{name}_w{window}'],old[f'{name}_w{window}']);baseline_arrays+=1
        source_frames+=len(native);output_frames+=len(times)
        print(json.dumps(dict(event='local_tiles_verified',video_id=vid,completed_profiles=profiles,valid_region_costs=valid_count*16)),flush=True)
    assert source_frames==17762 and output_frames==35524 and profiles==256 and baseline_arrays==96 and valid_count==70280
    dump(target,dict(status='passed',videos=32,source_samples=source_frames,output_samples=output_frames,valid_comparisons=valid_count,valid_region_costs_rebuilt=valid_count*16,raw_comparison_arrays_rebuilt=128,derived_profile_arrays_rebuilt=profiles,exact_baseline_arrays=baseline_arrays,maximum_region_cost_error=maximum_cost,maximum_pool_error=maximum_pool,maximum_channel_error=maximum_channel,maximum_profile_error=maximum_profile,verifier_sha256=sha(Path(__file__)),protocol_sha256=sha(folder/'protocol.json'),receipt_sha256=sha(folder/'receipts.json'),scope='All direct source-window region costs,local pooling,normalization and profiles;fixed control channels/profiles exact. No encoder rerun,pan/object semantics,human review or segmentation performance.',new_model_forwards=0,paid_calls=0))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('cache_id');main(parser.parse_args().cache_id)
