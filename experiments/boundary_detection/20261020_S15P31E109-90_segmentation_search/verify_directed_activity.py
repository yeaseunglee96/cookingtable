"""Independent sorted top4,reduced quantile and per-channel lag reconstruction."""
import argparse
import json
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump


def main(cache_id):
    folder=HERE/'feature_sets'/cache_id;target=folder/'independent_cache_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());receipts=json.loads((folder/'receipts.json').read_text());assert len(receipts)==32
    flows=json.loads((HERE/'feature_sets'/protocol['flow_feature_set']/'receipts.json').read_text());olds=json.loads((HERE/'feature_sets'/protocol['old_activity_feature_set']/'receipts.json').read_text())
    frames=0;maximum=0.;legacy_checked=0;raw_error=0.;channel_error=0.
    for vid,r in receipts.items():
        assert sha(ROOT/r['source'])==r['sha256'] and sha(ROOT/flows[vid]['source'])==flows[vid]['sha256'] and sha(ROOT/olds[vid]['source'])==olds[vid]['sha256']
        with np.load(ROOT/r['source']) as c:data={k:c[k].copy() for k in c.files}
        with np.load(ROOT/flows[vid]['source']) as c:flow=c['flow'].astype(float);times=c['times'].copy()
        with np.load(ROOT/olds[vid]['source']) as c:old=c['activity'].copy()
        np.testing.assert_array_equal(times,np.arange(len(times))/4);np.testing.assert_array_equal(times,data['times']);np.testing.assert_array_equal(old,data['legacy_activity'])
        components=[flow[:,:,3],flow[:,:,4],np.where(flow[:,:,1]>0,flow[:,:,1],0),np.where(flow[:,:,1]<0,-flow[:,:,1],0),np.where(flow[:,:,2]>0,flow[:,:,2],0),np.where(flow[:,:,2]<0,-flow[:,:,2],0)]
        raw=np.column_stack([np.sort(c,axis=1)[:,-4:].sum(axis=1)/4 for c in components]);raw_error=max(raw_error,float(np.max(abs(raw-data['directed_raw']))));np.testing.assert_allclose(raw,data['directed_raw'],rtol=1e-12,atol=1e-12)
        sorted_raw=np.sort(raw,axis=0);index=(len(raw)-1)*.95;lo=int(np.floor(index));hi=int(np.ceil(index));q95=sorted_raw[lo]*(hi-index)+sorted_raw[hi]*(index-lo) if lo!=hi else sorted_raw[lo]
        scale=np.maximum(np.maximum(q95,raw.max(axis=0)/100),1e-12);extra=np.minimum(1,np.maximum(0,raw/scale)).astype(np.float32)
        np.testing.assert_allclose(scale,r['normalization']['scale'],rtol=1e-12,atol=1e-12)
        for name,expected in [('radial6',np.concatenate([old,extra[:,:2]],axis=1)),('direction10',np.concatenate([old,extra],axis=1))]:
            channel_error=max(channel_error,float(np.max(abs(expected-data[name]))));np.testing.assert_allclose(expected,data[name],rtol=0,atol=1e-7);np.testing.assert_array_equal(data[name][:,:4],old);legacy_checked+=1
            for window in [2,4]:
                check=np.empty((len(times),17,expected.shape[1]),np.float32)
                for lag in range(17):
                    for channel in range(expected.shape[1]):check[:,lag,channel]=np.interp(times-window+lag*(2*window/16),times,expected[:,channel])
                check=check.reshape(len(times),-1);error=float(np.max(abs(check-data[f'{name}_w{window}'])));assert error<=1e-7;maximum=max(maximum,error)
        frames+=len(times)
    assert frames==35524 and legacy_checked==64
    dump(target,dict(status='passed',videos=32,frames=frames,legacy_streams_exact=64,derived_profile_arrays_checked=128,maximum_profile_error=maximum,maximum_raw_reduction_error=raw_error,maximum_channel_error=channel_error,verifier_sha256=sha(Path(__file__)),protocol_sha256=sha(folder/'protocol.json'),new_model_forwards=0,new_flow_frames=0,paid_calls=0,scope='All derived channels and lag vectors independently reconstructed;no segmentation performance or hand/object semantics established.'))
    print(json.dumps(dict(status='passed',videos=32,frames=frames,maximum_profile_error=maximum)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('cache_id');main(parser.parse_args().cache_id)
