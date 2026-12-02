"""Independent saved-score checks;full holdout support counts and nonzero samples."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from border_change_model import FrozenJointControls
from joint_profile_model import JointProfiles


def main(run):
    folder=HERE/'runs'/run;target=folder/'reciprocal_curve_validation.json';assert not target.exists()
    start=time.perf_counter();commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config']
    validation=json.loads((folder/'validation.json').read_text());assert validation['status']=='passed' and validation['conditions']==87616
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    archive=QueryScoreArchive(cfg['score_archive_run']);old=FrozenJointControls(archive,cfg)
    feature_cfg=json.loads((HERE/'config_joint_profiles.json').read_text());features=JointProfiles(archive,feature_cfg)
    assert features.receipt==protocol['content_features']['source_features']
    assert old.receipt['old_curves']==protocol['content_features']['old_curves']
    groups={r['id']:r['source_group'] for r in protocol['inputs']};folds=protocol['fold_by_video']
    for (fold,vid),refs in features.references.items():assert refs and all(folds[r]!=fold and groups[r]!=groups[vid] for r in refs)
    seen=set();one_way=0;holdout_reverse=0;support_rows=0;supported_samples=0;nonzero_samples=0;zero_samples=0
    candidate_values=0;max_interp=max_score=0.;cache={};checks=[]
    path=folder/'reciprocal_score_curves.jsonl.gz'
    with threadpool_limits(limits=2),gzip.open(path,'rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);fold,vid,window,mode,method=r['outer_fold'],r['video_id'],r['profile_window_s'],r['negative_mode'],r['method']
            key=fold,vid,window,mode,method;assert key not in seen;seen.add(key)
            times=features.times[vid];native=np.asarray(r['native_scores'],float);candidate=np.asarray(r['candidate_scores'],float)
            supported=np.asarray(r['supported_native'],bool);counts=np.asarray(r['supporting_templates'],int)
            assert r['fps']==4 and r['time_origin_s']==0
            assert native.shape==times.shape==supported.shape==counts.shape
            assert np.isfinite(native).all() and np.all((native>=0)&(native<=1)) and (counts>=0).all()
            anchors=archive.anchors[fold,vid];assert candidate.shape==anchors.shape
            lower=np.clip(np.searchsorted(times,anchors,side='right')-1,0,len(times)-2)
            weight=np.clip((anchors-times[lower])/(times[lower+1]-times[lower]),0,1)
            expected=native[lower]*(1-weight)+native[lower+1]*weight
            error=float(np.max(abs(candidate-expected)));max_interp=max(max_interp,error);assert error<=2e-12;candidate_values+=len(candidate)
            original=old.old.query(fold,vid,'joint75',window,mode)
            if method=='one_way':
                np.testing.assert_array_equal(native,original['native']);np.testing.assert_array_equal(candidate,original['candidate']);assert supported.all();one_way+=1
                continue
            assert method in ['reverse1','reverse3','reverse7'] and r['one_way_error']<=2e-9
            assert not native[~supported].any() and np.all(native<=original['native']+2e-9)
            if folds[vid]!=fold:continue
            # Rebuild positive distances over the whole heldout query from direct
            # vector subtraction,not cdist. Cache only current query/window/mode.
            bkey=fold,vid,window,mode
            if bkey not in cache:
                cache.clear();p=[];n=[]
                for ref in features.references[fold,vid]:
                    bank=features.banks[fold,ref,window,mode];z=features.data[ref,'joint75',window]
                    p.extend(z[bank['positive_indices']]);n.extend(z[bank['background_indices']])
                q=features.data[vid,'joint75',window];p=np.asarray(p);n=np.asarray(n)
                d=np.column_stack([np.sum((q-template)**2,axis=1) for template in p])
                cache[bkey]=(q,p,n,d,np.sort(d,axis=0))
            q,p,n,d,ordered=cache[bkey]
            assert r['positive_examples']==len(p) and r['negative_examples']==len(n)
            rank=int(method.removeprefix('reverse'));cutoff=ordered[min(rank,len(q))-1]
            eligible=d<=cutoff[None,:]+1e-12;actual_counts=eligible.sum(axis=1);kp=min(3,len(p))
            np.testing.assert_array_equal(counts,actual_counts);np.testing.assert_array_equal(supported,actual_counts>=kp)
            indices=np.flatnonzero(supported)
            samples=sorted(set(indices[[0,len(indices)//2,-1]].tolist())) if len(indices) else []
            unsup=np.flatnonzero(~supported)
            if len(unsup):samples.append(int(unsup[0]))
            maximum=0.
            for index in samples:
                expected=0.
                if supported[index]:
                    dp=np.sort(d[index,eligible[index]])[:kp].mean()
                    dn=np.sort(np.sum((n-q[index])**2,axis=1))[:min(3,len(n))].mean();total=dp+dn
                    expected=dn/total if total>1e-12 else .5;supported_samples+=1
                    nonzero_samples+=int(expected>1e-12)
                else:zero_samples+=1
                error=abs(expected-native[index]);maximum=max(maximum,error);assert error<=2e-9,(key,index,error)
            max_score=max(max_score,maximum);support_rows+=len(native);holdout_reverse+=1
            checks.append(dict(fold=fold,video_id=vid,window_s=window,negative_mode=mode,method=method,
                native_frames=len(native),supported_frames=int(supported.sum()),sampled_indices=samples,maximum_score_error=maximum))
    expected={(f,v,w,n,m) for f,v in archive.anchors for w in cfg['profile_windows_s'] for n in cfg['negative_modes'] for m in cfg['methods']}
    assert seen==expected and len(seen)==2048 and one_way==512 and holdout_reverse==384 and support_rows==426288
    assert supported_samples>0 and nonzero_samples>0 and zero_samples>0
    dump(folder/'reciprocal_curve_sample_checks.json',checks)
    names=['verify_reciprocal_curves.py','joint_profile_model.py','content_profile_model.py','event_profile_model.py','query_score_archive.py']
    dump(target,dict(status='passed',execution_code_commit=commit,source_hashes={n:sha(HERE/n) for n in names},
        input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','reciprocal_score_curves.jsonl.gz']},
        curves_checked=2048,one_way_arrays_exact=512,candidate_values_checked=candidate_values,maximum_interpolation_error=max_interp,
        heldout_reverse_curves_checked=384,heldout_native_support_rows_checked=support_rows,supported_score_samples_checked=supported_samples,nonzero_score_samples_checked=nonzero_samples,
        unsupported_score_samples_checked=zero_samples,maximum_reverse_sample_error=max_score,
        sample_checks_sha256=sha(folder/'reciprocal_curve_sample_checks.json'),seconds=time.perf_counter()-start,paid_calls=0,new_model_forwards=0,
        scope='All2048saved curves/interpolation constraints;512exact W42native/candidate arrays;all426288heldout reverse support counts independently rebuilt. Score samples selected from first/middle/last supported times plus unsupported checks;nonzero sample count recorded separately. Remaining native scores and outer-training reverse support not independently distance-recomputed.'))
    print(json.dumps(dict(status='passed',curves=2048,one_way=512,support_rows=support_rows,supported_samples=supported_samples,nonzero_samples=nonzero_samples,zero_samples=zero_samples,max_reverse_error=max_score)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
