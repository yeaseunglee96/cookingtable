"""Full saved-feature equivalence audit;no detector selection or new inference."""
import json
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump


def main():
    folder=HERE/'feature_sets/20261020_tile_content_profiles_v1';target=folder/'representation_equivalence.json';assert not target.exists()
    assert json.loads((folder/'independent_cache_validation.json').read_text())['status']=='passed'
    receipts=json.loads((folder/'receipts.json').read_text());pairs=[('fixed4','assignment4',0,1),('fixed4','nearest4',0,2),('assignment4','nearest4',1,2)]
    summaries={a+'/'+b:dict(raw_comparisons=0,raw_comparisons_exact=0,maximum_raw_difference=0.,channel_arrays=0,channel_arrays_exact=0,profile_arrays=0,profile_arrays_exact=0,maximum_profile_difference=0.) for a,b,_,_ in pairs}
    identity=valid_count=0;records=[]
    for vid,record in receipts.items():
        assert sha(ROOT/record['source'])==record['sha256']
        with np.load(ROOT/record['source']) as f:data={name:f[name].copy() for name in f.files}
        valid=data['valid_comparisons'];permutations=data['assignments'][valid];same=np.all(permutations==np.arange(16),axis=1)
        identity+=int(same.sum());valid_count+=len(same);row=dict(video_id=vid,valid_comparisons=len(same),identity_assignments=int(same.sum()),pairs={})
        for a,b,ia,ib in pairs:
            x=data['scores_2fps'][:,:,ia][valid];y=data['scores_2fps'][:,:,ib][valid];key=a+'/'+b;summary=summaries[key]
            exact=int(np.count_nonzero(x==y));difference=float(np.max(abs(x-y)));summary['raw_comparisons']+=len(x);summary['raw_comparisons_exact']+=exact;summary['maximum_raw_difference']=max(summary['maximum_raw_difference'],difference)
            summary['channel_arrays']+=1;summary['channel_arrays_exact']+=int(np.array_equal(data[a],data[b]));profile_exact=0
            for window in [2,4]:
                xp=data[f'{a}_w{window}'];yp=data[f'{b}_w{window}'];summary['profile_arrays']+=1;same_profile=np.array_equal(xp,yp);summary['profile_arrays_exact']+=int(same_profile);profile_exact+=int(same_profile);summary['maximum_profile_difference']=max(summary['maximum_profile_difference'],float(np.max(abs(xp-yp))))
            row['pairs'][key]=dict(raw_comparisons_exact=exact,maximum_raw_difference=difference,profile_arrays_exact=profile_exact)
        records.append(row)
    assert valid_count==70280 and all(s['profile_arrays']==64 and s['channel_arrays']==32 for s in summaries.values())
    result=dict(status='saved_feature_equivalence_complete',videos=32,valid_comparisons=valid_count,identity_assignments=identity,nonidentity_assignments=valid_count-identity,pairs=summaries,per_video=records,
                protocol_sha256=sha(folder/'protocol.json'),receipt_sha256=sha(folder/'receipts.json'),independent_validation_sha256=sha(folder/'independent_cache_validation.json'),generator_sha256=sha(Path(__file__)),
                scope='All saved feature arrays and valid raw positions compared exactly. Different features do not establish useful discrimination or different detector predictions. Not a new benchmark.',new_model_forwards=0,new_decoded_frames=0,paid_calls=0)
    dump(target,result);print(json.dumps({k:v for k,v in result.items() if k!='per_video'}),flush=True)


if __name__=='__main__':main()
