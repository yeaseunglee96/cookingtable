"""Independent scalar fusion of all native scores and candidate interpolations."""
import gzip
import itertools
import json
import numpy as np
from search import HERE


def verify_curves(folder,protocol,models):
    cfg=protocol['config'];endpoints={};lookup={};seen=set();native_positions=interpolated=endpoint_exact=0;max_native=max_interp=0.
    with gzip.open(HERE/'runs'/cfg['endpoint_curve_source_run']/'directed_score_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            if r['representation'] in ['legacy4','assignment4']:
                key=r['outer_fold'],r['video_id'],r['representation'],r['profile_window_s'],r['negative_mode'];assert key not in endpoints;endpoints[key]=r
    assert len(endpoints)==1024
    with gzip.open(folder/'directed_score_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['outer_fold'],r['video_id'],r['representation'],r['profile_window_s'],r['negative_mode'];assert key not in seen;seen.add(key)
            fold,vid,rep,window,mode=key;native=np.asarray(r['native_scores']);candidate=np.asarray(r['candidate_scores']);anchors=models.archive.anchors[fold,vid];times=models.times[vid]
            assert len(native)==len(times) and len(candidate)==len(anchors)
            assert np.isfinite(native).all() and np.all((native>=0)&(native<=1))
            if rep in ['legacy4','assignment4']:
                original=endpoints[key];assert r['native_scores']==original['native_scores'] and r['candidate_scores']==original['candidate_scores'] and r['neutral_frames']==original['neutral_frames'];endpoint_exact+=1
            else:
                a=endpoints[fold,vid,'legacy4',window,mode]['native_scores'];b=endpoints[fold,vid,'assignment4',window,mode]['native_scores']
                if rep=='late50':expected=[(x+y)/2 for x,y in zip(a,b)]
                elif rep=='either':expected=[max(x,y) for x,y in zip(a,b)]
                elif rep=='both':expected=[min(x,y) for x,y in zip(a,b)]
                else:raise AssertionError(rep)
                error=float(np.max(abs(native-expected)));assert error<=1e-15;max_native=max(max_native,error);native_positions+=len(native)
                assert r['neutral_frames']==sum(x==.5 and y==.5 for x,y in zip(a,b))
            expected=[]
            for t in anchors:
                x=min(max(t*4,0),len(native)-1);lo=int(np.floor(x));hi=int(np.ceil(x));expected.append(native[lo]*(1-(x-lo))+native[hi]*(x-lo))
            error=float(np.max(abs(candidate-np.asarray(expected))));assert error<=1e-12;max_interp=max(max_interp,error);interpolated+=len(anchors);lookup[key]=candidate
    wanted=set(itertools.product(range(4),models.times,cfg['representations'],cfg['profile_windows_s'],cfg['negative_modes']))
    assert seen==wanted and len(seen)==2560 and endpoint_exact==1024
    return lookup,dict(curves_checked=len(seen),endpoint_curves_exact=endpoint_exact,fused_native_positions_checked=native_positions,candidate_positions_checked=interpolated,maximum_native_fusion_error=max_native,maximum_interpolation_error=max_interp,scope='All native scalar fusion and all candidate interpolation;endpoint curves verified byte-value exact against published W41,not new independent endpoint distance recomputation.')
