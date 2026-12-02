"""Independent native-distance samples and exhaustive candidate interpolation."""
import gzip
import itertools
import json
import numpy as np


def direct_ratio(vector,positive,negative,epsilon=1e-12):
    p=sorted(float(np.sum((r-vector)**2)) for r in positive)[:3]
    n=sorted(float(np.sum((r-vector)**2)) for r in negative)[:3]
    a=sum(p)/len(p);b=sum(n)/len(n)
    return .5 if a+b<=epsilon else b/(a+b)


def verify_curves(folder,protocol,models):
    cfg=protocol['config'];lookup={};seen=set();sample_count=0;sample_error=0.;interpolation_error=0.;candidate_positions=0
    with gzip.open(folder/'directed_score_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['outer_fold'],r['video_id'],r['representation'],r['profile_window_s'],r['negative_mode'];assert key not in seen;seen.add(key)
            fold,vid,rep,window,mode=key;times=models.times[vid];native=np.asarray(r['native_scores']);candidate=np.asarray(r['candidate_scores']);anchors=models.archive.anchors[fold,vid]
            assert len(native)==len(times) and len(candidate)==len(anchors)
            assert np.isfinite(native).all() and np.all((native>=0)&(native<=1)) and 0<=r['neutral_frames']<=len(times)
            expected=[]
            for t in anchors:
                x=min(max(t*4,0),len(native)-1);lo=int(np.floor(x));hi=int(np.ceil(x));expected.append(native[lo]*(1-(x-lo))+native[hi]*(x-lo))
            error=float(np.max(abs(candidate-np.asarray(expected))));assert error<=1e-12;interpolation_error=max(interpolation_error,error);candidate_positions+=len(anchors);lookup[key]=candidate
            if protocol['fold_by_video'][vid]!=fold:continue
            positives=[];negatives=[]
            for ref in models.references[fold,vid]:
                bank=models.banks[fold,ref,window,mode];values=models.data[ref,rep,window]
                positives.extend(values[bank['positive_indices']]);negatives.extend(values[bank['background_indices']])
            for index in sorted({window*4,(len(times)-1)//2,len(times)-1-window*4}):
                expected=direct_ratio(models.data[vid,rep,window][index],positives,negatives)
                error=abs(expected-native[index]);assert error<=5e-8,(key,index,expected,native[index],error)
                sample_error=max(sample_error,error);sample_count+=1
    wanted=set(itertools.product(range(4),models.times,cfg['representations'],cfg['profile_windows_s'],cfg['negative_modes']))
    assert seen==wanted and len(seen)==2048 and sample_count==1536
    return lookup,dict(curves_checked=len(seen),candidate_positions_checked=candidate_positions,native_distance_samples_checked=sample_count,maximum_sample_ratio_error=sample_error,maximum_interpolation_error=interpolation_error,scope='All interpolations;3 native direct-distance samples per held-out query/representation/window/background. Remaining native distances are not independently recomputed.')
