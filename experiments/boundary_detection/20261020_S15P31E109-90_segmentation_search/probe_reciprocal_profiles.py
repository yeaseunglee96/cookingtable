"""Four fixed fold/query pilots for reverse-neighbor support,without detector metrics."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump, table
from query_score_archive import QueryScoreArchive
from joint_profile_model import JointProfiles
from event_profile_model import SavedJointProfiles
from reciprocal_profile_scores import reverse_supported_scores


def main():
    out=HERE/'diagnostics/20261020_reciprocal_pilot_v1';out.mkdir(exist_ok=False);start=time.perf_counter()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    cfg=json.loads((HERE/'config_joint_profiles.json').read_text(encoding='utf-8'))
    archive=QueryScoreArchive(cfg['score_archive_run']);model=JointProfiles(archive,cfg)
    frozen=SavedJointProfiles(archive,dict(joint_endpoint_curve_source_run='20261020_wave42_joint_profiles32'))
    folds=archive.protocol['fold_by_video'];groups={r['id']:r['source_group'] for r in archive.protocol['inputs']}
    queries={fold:min(vid for vid in folds if folds[vid]==fold) for fold in range(4)}
    checks=[];max_control=max_reverse=0.;distance_samples=0
    with threadpool_limits(limits=2):
        for fold,vid in queries.items():
            refs=model.references[fold,vid]
            assert all(folds[r]!=fold and groups[r]!=groups[vid] for r in refs)
            for window in [2,4]:
                q=model.data[vid,'joint75',window]
                for mode in ['uniform','proposals']:
                    positive=[];negative=[]
                    for ref in refs:
                        bank=model.banks[fold,ref,window,mode];z=model.data[ref,'joint75',window]
                        positive.extend(z[bank['positive_indices']]);negative.extend(z[bank['background_indices']])
                    p,n=np.array(positive),np.array(negative)
                    scores=reverse_supported_scores(q,p,n)
                    old=frozen.query(fold,vid,'joint75',window,mode)['native']
                    control_error=float(np.max(abs(scores['one_way']['scores']-old)));max_control=max(max_control,control_error)
                    assert control_error<=2e-9,('W42 control disagreement',fold,vid,window,mode,control_error)
                    # Independent direct vector subtraction per template,full sort
                    # along the query axis;no SciPy cdist or partial partition.
                    d=np.column_stack([np.sum((q-template)**2,axis=1) for template in p])
                    reverse_cutoffs={k:np.sort(d,axis=0)[min(k,len(q))-1] for k in [1,3,7]}
                    selected=sorted(set([0,len(q)//2,len(q)-1]))
                    for k in [1,3,7]:
                        expected_count=(d<=reverse_cutoffs[k][None,:]+1e-12).sum(axis=1)
                        np.testing.assert_array_equal(scores['reverse'+str(k)]['supporting_templates'],expected_count)
                        for index in selected:
                            eligible=d[index]<=reverse_cutoffs[k]+1e-12;dp=np.sort(d[index,eligible]);dn=np.sort(np.sum((n-q[index])**2,axis=1))[:min(3,len(n))].mean()
                            expected=0.
                            if len(dp)>=min(3,len(p)):
                                dp=dp[:min(3,len(p))].mean();total=dp+dn;expected=dn/total if total>1e-12 else .5
                            error=abs(expected-scores['reverse'+str(k)]['scores'][index]);max_reverse=max(max_reverse,error)
                            assert error<=2e-9,(vid,window,mode,k,index,error);distance_samples+=1
                    for name,values in scores.items():
                        checks.append(dict(fold=fold,video_id=vid,window_s=window,negative_mode=mode,method=name,
                            frames=len(q),supported_frames=int(values['supported'].sum()),positive_examples=len(p),negative_examples=len(n),
                            mean_score=float(values['scores'].mean()),control_error=control_error if name=='one_way' else None))
                    print(json.dumps(dict(event='reciprocal_pilot_query_window_checked',fold=fold,video_id=vid,window=window,mode=mode)),flush=True)
    assert len(checks)==64 and distance_samples==144
    table(out/'support_summary.csv',checks)
    names=['probe_reciprocal_profiles.py','reciprocal_profile_scores.py','joint_profile_model.py','content_profile_model.py','event_profile_model.py','query_score_archive.py','RECIPROCAL_PROFILE_PROTOCOL.md']
    dump(out/'receipt.json',dict(status='passed',execution_code_commit=commit,created_utc=datetime.now(timezone.utc).isoformat(),source_hashes={n:sha(HERE/n) for n in names},queries=queries,
        source_feature_inputs=model.receipt,frozen_curve_inputs=frozen.receipt,control_native_curves_checked=16,reverse_score_samples_checked=144,
        reverse_eligibility_all_rows_checked=True,maximum_control_error=max_control,maximum_reverse_sample_error=max_reverse,
        outputs={'support_summary.csv':sha(out/'support_summary.csv')},seconds=time.perf_counter()-start,
        model_calls=0,paid_calls=0,completed_detector_benchmark=False,scope='Four fixed first-lexicographic heldout queries,one per fold. All32feature caches loaded under historical provenance gates.16old native curves replayed;all pilot reverse-template eligibility counts and144score samples independently checked. No detector metrics or performance claim.'))
    print(json.dumps(dict(status='passed',controls=16,samples=144,maximum_control_error=max_control,maximum_reverse_sample_error=max_reverse)))


if __name__=='__main__':
    try:main()
    except Exception as error:
        target=HERE/'diagnostics/20261020_reciprocal_pilot_v1'
        if target.exists() and not (target/'receipt.json').exists():dump(target/'failure.json',dict(status='failed_partial_pilot_preserved',exception_type=type(error).__name__,message=str(error)))
        raise
