"""Independent direct-window/einsum scores and alternating-cycle assignments."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump
from verify_assignment_cycles import minimum_cycle_diagonal


def normalized(x):
    x=np.asarray(x,np.float64);length=np.sqrt(np.sum(x*x,axis=-1,keepdims=True));assert np.all(length>1e-12)
    return x/length


def main(cache_id):
    folder=HERE/'feature_sets'/cache_id;target=folder/'independent_cache_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];receipt=json.loads((folder/'receipts.json').read_text())
    assert json.loads((folder/'validation.json').read_text())['status']=='passed' and len(receipt)==32
    assert sha(HERE/'letterbox_content_features.py')==protocol['execution_source_sha256'] and sha(HERE/'config_letterbox_content.json')==protocol['config_sha256']
    assert all(sha(HERE/n)==v for n,v in protocol['dependencies'].items())
    source=HERE/'feature_sets'/cfg['source_feature_set'];grid=HERE/'feature_sets'/cfg['time_grid_feature_set']
    assert sha(source/'usage_receipt.json')==protocol['source_encoder_usage_sha256'] and sha(source/'publication_validation.json')==protocol['source_publication_sha256']
    for parent in [source,grid]:assert all(sha(parent/n)==v for n,v in protocol['source_hashes'][parent.name].items())
    sources=json.loads((source/'receipts.json').read_text());grids=json.loads((grid/'receipts.json').read_text())
    maximum_raw=maximum_channel=maximum_profile=0.;minimum_cycle=0.;native_frames=output_frames=assignments=profiles=raw_arrays=0
    for vid,r in receipt.items():
        assert sha(ROOT/r['source'])==r['sha256'] and sha(ROOT/sources[vid]['source'])==sources[vid]['sha256'] and sha(ROOT/grids[vid]['source'])==grids[vid]['sha256']
        assert r['source_tile_sha256']==sources[vid]['sha256'] and r['source_grid_sha256']==grids[vid]['sha256']
        with np.load(ROOT/r['source']) as f:data={k:f[k].copy() for k in f.files}
        with np.load(ROOT/sources[vid]['source']) as f:x=normalized(f['dino_tiles']);native=f['times'].copy()
        with np.load(ROOT/grids[vid]['source']) as f:times=f['times'].copy()
        assert np.array_equal(native,data['source_times']) and np.array_equal(times,data['times']) and np.array_equal(native,np.arange(len(native))/2) and np.array_equal(times,np.arange(len(times))/4)
        for name,value in data.items():assert hashlib.sha256(value.tobytes()).hexdigest()==r['output_array_sha256'][name]
        for comparison,spec in enumerate(cfg['comparisons']):
            w=int(spec['window_s']*2);half=int(spec['gap_s']);indices=np.arange(w+half,len(x)-w-half+1)
            expected_mask=np.zeros(len(x),bool);expected_mask[indices]=True;assert np.array_equal(data['valid_comparisons'][:,comparison],expected_mask)
            assert np.all(data['scores_2fps'][~expected_mask,comparison]==0) and np.all(data['assignments'][~expected_mask,comparison]==-1)
            for start in range(0,len(indices),64):
                batch=indices[start:start+64]
                left=normalized(np.stack([np.add.reduce(x[t-half-w:t-half],axis=0)/w for t in batch]))
                right=normalized(np.stack([np.add.reduce(x[t+half:t+half+w],axis=0)/w for t in batch]))
                cost=np.clip(1-np.einsum('tid,tjd->tij',left,right,optimize=True),0,2);cost[cost<=cfg['cost_zero_tolerance']]=0
                perm=data['assignments'][batch,comparison];diagonal=minimum_cycle_diagonal(cost,perm)
                assert np.min(diagonal)>=-cfg['negative_cycle_tolerance'],(vid,comparison,float(np.min(diagonal)));minimum_cycle=min(minimum_cycle,float(np.min(diagonal)))
                own=cost[np.arange(len(batch))[:,None],np.arange(16)[None,:],perm]
                fixed=np.add.reduce(np.diagonal(cost,axis1=1,axis2=2),axis=1)/16
                bijective=np.add.reduce(own,axis=1)/16;nearest=(np.add.reduce(np.min(cost,axis=1),axis=1)+np.add.reduce(np.min(cost,axis=2),axis=1))/32
                expected=np.column_stack([fixed,bijective,nearest]);actual=data['scores_2fps'][batch,comparison]
                error=float(np.max(abs(expected-actual)));assert error<=cfg['independent_raw_tolerance'];maximum_raw=max(maximum_raw,error)
                assert np.all(actual[:,2]<=actual[:,1]+1e-12) and np.all(actual[:,1]<=actual[:,0]+1e-12)
                assignments+=len(batch)
            raw_arrays+=1
        for index,name in enumerate(cfg['representations']):
            raw=np.stack([np.interp(times,native,data['scores_2fps'][:,j,index]) for j in range(4)],axis=1)
            ordered=np.sort(raw,axis=0);position=(len(raw)-1)*.95;lo=int(np.floor(position));hi=int(np.ceil(position));q95=ordered[lo]+(position-lo)*(ordered[hi]-ordered[lo]);scale=np.maximum(np.maximum(q95,np.max(raw,axis=0)/100),1e-12)
            assert np.allclose(scale,r['normalization'][name]['scale'],rtol=1e-12,atol=1e-12)
            values=np.minimum(1,np.maximum(0,raw/scale)).astype(np.float32);error=float(np.max(abs(values-data[name])));assert error<=1e-7;maximum_channel=max(maximum_channel,error)
            for window in cfg['profile_windows_s']:
                expected=np.empty((len(times),17,4),np.float32)
                for lag in range(17):
                    for channel in range(4):expected[:,lag,channel]=np.interp(times-window+lag*(2*window/16),times,values[:,channel])
                error=float(np.max(abs(expected.reshape(len(times),68)-data[f'{name}_w{window}'])));assert error<=1e-7;maximum_profile=max(maximum_profile,error);profiles+=1
        native_frames+=len(native);output_frames+=len(times)
        print(json.dumps(dict(event='tile_content_verified',video_id=vid,completed_profiles=profiles,assignments_certified=assignments)),flush=True)
    assert native_frames==17762 and output_frames==35524 and profiles==192 and raw_arrays==128
    result=dict(status='passed',videos=32,source_samples=native_frames,output_samples=output_frames,raw_comparison_arrays_rebuilt=128,assignments_certified_by_negative_cycles=assignments,minimum_cycle_diagonal=minimum_cycle,
                derived_profile_arrays_rebuilt=profiles,maximum_raw_score_error=maximum_raw,maximum_channel_error=maximum_channel,maximum_profile_error=maximum_profile,
                verifier_sha256=sha(Path(__file__)),cycle_verifier_sha256=sha(HERE/'verify_assignment_cycles.py'),protocol_sha256=sha(folder/'protocol.json'),receipt_sha256=sha(folder/'receipts.json'),
                scope='All source-cache/window scores,assignment bijections and alternating-cycle optimality,normalization and profiles reconstructed. Source DINO encoder not rerun,no verified object/action semantics or segmentation performance.',new_model_forwards=0,new_flow_frames=0,new_decoded_frames=0,paid_calls=0)
    dump(target,result);print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('cache_id');main(parser.parse_args().cache_id)
