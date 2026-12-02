"""Independent channel/percentile/interpolation/profile reconstruction,no models."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump


def interpolate(times,values,targets):
    left=np.clip(np.searchsorted(times,targets,side='right')-1,0,len(times)-1)
    right=np.minimum(left+1,len(times)-1);width=times[right]-times[left]
    weight=np.clip(np.divide(targets-times[left],width,out=np.zeros_like(targets,dtype=float),where=width>0),0,1)
    return values[left]*(1-weight)+values[right]*weight


def verify(cache_id):
    out=HERE/'feature_sets'/cache_id;target=out/'independent_cache_validation.json';assert not target.exists()
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    source=HERE/'feature_sets'/protocol['flow_feature_set']
    assert sha(source/'protocol.json')==protocol['flow_protocol_sha256'] and sha(source/'receipts.json')==protocol['flow_receipts_sha256']
    assert sha(SNAPSHOT/'feature_receipts.json')==protocol['classic_receipts_sha256']
    assert sha(base.__file__)==protocol['classic_signal_source_sha256']
    flows=json.loads((source/'receipts.json').read_text(encoding='utf-8'));classics=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    records=json.loads((out/'receipts.json').read_text(encoding='utf-8'));assert set(records)==set(flows)==set(classics) and len(records)==32
    checked=[]
    for vid,record in records.items():
        fr=flows[vid];cr=classics[vid]
        assert sha(ROOT/record['source'])==record['sha256']
        assert sha(ROOT/fr['source'])==record['source_flow_sha256']==fr['sha256']
        assert sha(ROOT/cr['source'])==record['source_classic_sha256']==cr['sha256']
        with np.load(ROOT/fr['source']) as cache:times=cache['times'].copy();flow=cache['flow'].astype(np.float64)
        with np.load(ROOT/cr['source']) as cache:classic={key:cache[key].copy() for key in cache.files}
        with np.load(ROOT/record['source']) as cache:arrays={key:cache[key].copy() for key in cache.files}
        assert np.array_equal(times,arrays['times']) and len(times)==record['samples']
        assert set(arrays)=={'times','activity','profile_w2','profile_w4'}
        for key,value in arrays.items():
            assert np.isfinite(value).all() and hashlib.sha256(value.tobytes()).hexdigest()==record['output_array_sha256'][key]
        raw=np.column_stack([np.sort(flow[:,:,0],axis=1)[:,-4:].mean(axis=1),np.sort(flow[:,:,5],axis=1)[:,-4:].mean(axis=1),
            interpolate(classic['times'],classic['center_motion'],times),interpolate(classic['times'],base.signals(classic)['hsv_full'],times)])
        ordered=np.sort(raw,axis=0);position=(len(times)-1)*.95;lo=math.floor(position);hi=math.ceil(position)
        q95=ordered[lo]+(ordered[hi]-ordered[lo])*(position-lo)
        maximum=np.array([max(raw[:,j]) for j in range(4)]);scales=np.array([max(q95[j],maximum[j]/100,1e-12) for j in range(4)])
        for key,value in [('q95',q95),('maximum',maximum),('scale',scales)]:np.testing.assert_allclose(record['normalization'][key],value,atol=1e-10,rtol=1e-10)
        assert record['normalization']['zero_channels']==(maximum==0).tolist()
        assert record['normalization']['relative_scale_floor_used']==(maximum/100>q95).tolist()
        activity=np.minimum(1,np.maximum(0,raw/scales)).astype(np.float32)
        assert arrays['activity'].shape==(len(times),4)
        maximum_error=float(np.max(abs(activity-arrays['activity'])));assert maximum_error<2e-6
        for window in [2,4]:
            values=np.empty((len(times),17,4),float)
            for index in range(17):
                offset=-window+index*(window/8)
                for channel in range(4):values[:,index,channel]=interpolate(times,activity[:,channel],times+offset)
            expected=values.reshape(len(times),68).astype(np.float32);actual=arrays[f'profile_w{window}']
            assert actual.shape==expected.shape and actual.dtype==np.float32
            error=float(np.max(abs(expected-actual)));assert error<2e-6;maximum_error=max(maximum_error,error)
        checked.append(dict(video_id=vid,frames=len(times),maximum_abs_error=maximum_error))
        print(json.dumps(dict(event='activity_profiles_independently_checked',video=vid,completed=len(checked),maximum_error=maximum_error)),flush=True)
    result=dict(status='passed',videos_checked=32,derived_activity_grid_frames=sum(r['frames'] for r in checked),checks=checked,
        protocol_sha256=sha(out/'protocol.json'),receipts_sha256=sha(out/'receipts.json'),verifier_sha256=sha(Path(__file__)),
        scope='All cached channels,normalization statistics,manual time interpolation,68-dimensional profiles and hashes reconstructed. Existing classic HSV signal function held fixed;no claim to revalidate original flow estimation or semantic boundaries.',
        new_encoder_forwards=0,new_flow_frames=0,paid_calls=0)
    dump(target,result);print(json.dumps({key:value for key,value in result.items() if key!='checks'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('cache_id');verify(parser.parse_args().cache_id)
