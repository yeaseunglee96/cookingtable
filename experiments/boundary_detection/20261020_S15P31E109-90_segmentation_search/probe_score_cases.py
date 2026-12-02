"""Independent numerical preparation audit;no detector selection or F1 evaluation."""
import hashlib
import json
import math
import subprocess
from datetime import datetime,timezone
import numpy as np
from search import HERE,ROOT,dump,sha
from query_score_archive import QueryScoreArchive
from score_case_inputs import ScoreCaseInputs


def independent_descriptor(anchors,base,times,native,context,centered):
    blocks=[]
    for offset in ([-1,0,1] if context else [0]):
        targets=np.clip(anchors+offset,times[0],times[-1])
        j=np.clip(np.searchsorted(times,targets,side='right')-1,0,len(times)-2)
        w=(targets-times[j])/(times[j+1]-times[j])
        blocks.append(np.column_stack([base,native[j]*(1-w[:,None])+native[j+1]*w[:,None]]))
    values=np.column_stack(blocks);ordered=np.sort(values,axis=0);n=len(values)
    center=(ordered[(n-1)//2]+ordered[n//2])/2 if centered else np.zeros(values.shape[1])
    return (values-center)/math.sqrt(values.shape[1]),center


def independent_bank(times,truth,cfg):
    def nearest(t):return min(range(len(times)),key=lambda i:(abs(float(times[i])-t),i))
    p=set();missing=[]
    for i,t in enumerate(truth):
        j=nearest(t)
        if abs(float(times[j])-t)<=cfg['positive_tolerance_s']+1e-9:p.add(j)
        else:missing.append(i)
    negative=set();i=0
    while i*cfg['negative_stride_s']<=float(times[-1])+1e-9:
        t=i*cfg['negative_stride_s'];j=nearest(t);i+=1
        if abs(float(times[j])-t)<=cfg['positive_tolerance_s']+1e-9 and all(abs(float(times[j])-r)>cfg['negative_margin_s']+1e-9 for r in truth):negative.add(j)
    return dict(positive=sorted(p),negative=sorted(negative),unrepresented_reference_indices=missing)


def direct_distances(row,examples,groups,balanced):
    d=[math.fsum(float(a-b)**2 for a,b in zip(row,r)) for r in examples]
    if balanced:d=[min(x for x,g in zip(d,groups) if g==group) for group in sorted(set(groups))]
    return math.fsum(sorted(d)[:3])/min(3,len(d))


def main():
    out=HERE/'diagnostics/20261020_score_cases_v1';out.mkdir(exist_ok=False)
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    cfg=json.loads((HERE/'config_score_case_prep.json').read_text());archive=QueryScoreArchive(cfg['score_archive_run']);model=ScoreCaseInputs(archive,cfg)
    hashes=[];banks=[];max_error=0.
    for (f,vid,view),actual in sorted(model.features.items()):
        times,native=model.native[f,vid];expected,center=independent_descriptor(archive.anchors[f,vid],model.base[f,vid],times,native,view.startswith('context'),view.endswith('center'))
        error=float(np.max(abs(actual-expected)));max_error=max(max_error,error)
        np.testing.assert_allclose(actual,expected,atol=2e-12,rtol=0);np.testing.assert_allclose(model.centers[f,vid,view],center,atol=2e-12,rtol=0)
        hashes.append(dict(fold=f,video_id=vid,view=view,shape=list(actual.shape),sha256=hashlib.sha256(actual.astype('<f8').tobytes()).hexdigest(),maximum_error=error))
    for (f,vid),actual in sorted(model.banks.items()):
        assert model.folds[vid]!=f
        truth=[r['time_s'] for r in model.items[vid]['boundaries']]
        expected=independent_bank(archive.anchors[f,vid],truth,cfg)
        for k in expected:np.testing.assert_array_equal(actual[k],expected[k])
        banks.append(dict(fold=f,video_id=vid,**expected))
    for (f,vid),refs in model.references.items():
        expected=sorted(r for r in model.items if model.folds[r]!=f and model.groups[r]!=model.groups[vid])
        assert refs==expected and all((f,r) in model.banks for r in refs)
        assert all((f,r) not in model.banks for r in model.items if model.folds[r]==f)
    pilots=[]
    for f in sorted(set(model.folds.values())):
        vid=min(v for v in model.items if model.folds[v]==f)
        for view in cfg['feature_views']:
            p,n,pg,ng=model.templates(f,vid,view);q=model.features[f,vid,view]
            for aggregation in cfg['aggregations']:
                result=model.score(f,vid,view,aggregation);checks=[]
                for i in sorted(set([0,len(q)//2,len(q)-1])):
                    dp=direct_distances(q[i],p,pg,aggregation=='group_min');dn=direct_distances(q[i],n,ng,aggregation=='group_min')
                    score=dn/(dp+dn) if dp+dn>1e-12 else .5
                    np.testing.assert_allclose([result['positive_distance'][i],result['negative_distance'][i],result['scores'][i]],[dp,dn,score],atol=2e-12,rtol=0)
                    checks.append(dict(candidate_index=i,score=score,positive_distance=dp,negative_distance=dn))
                pilots.append(dict(fold=f,video_id=vid,view=view,aggregation=aggregation,positive_cases=len(p),negative_cases=len(n),positive_groups=len(set(pg)),negative_groups=len(set(ng)),score_rows=len(q),score_sha256=hashlib.sha256(result['scores'].astype('<f8').tobytes()).hexdigest(),direct_checks=checks))
    assert len(hashes)==512 and len(banks)==96 and len(pilots)==32
    dump(out/'descriptor_hashes.json',hashes);dump(out/'reference_cases.json',banks);dump(out/'pilot_checks.json',pilots)
    source_names=['config_score_case_prep.json','SCORE_CASE_PROTOCOL.md','score_case_features.py','score_case_neighbors.py','score_case_inputs.py','test_score_cases.py','probe_score_cases.py','run_score_case_prep.py']
    receipt=dict(status='passed_preparation_only',execution_code_commit=commit,completed_utc=datetime.now(timezone.utc).isoformat(),source_hashes={n:sha(HERE/n) for n in source_names},inputs=model.receipt,
        descriptor_tables=len(hashes),maximum_descriptor_error=max_error,reference_case_banks=len(banks),reference_pools=len(model.references),pilot_score_arrays=len(pilots),direct_ratio_samples=sum(len(p['direct_checks']) for p in pilots),
        empty_positive_banks=sum(not b['positive'] for b in banks),empty_negative_banks=sum(not b['negative'] for b in banks),unrepresented_reference_instances=sum(len(b['unrepresented_reference_indices']) for b in banks),
        paid_calls=0,new_encoder_inference=0,new_trainable_heads=0,detector_benchmark_run=False,scope='Same-outer-fold inputs;held-out-fold labels excluded from cases. Training-label feature reuse caveat retained. No F1 or interval improvement claimed.',
        artifact_hashes={n:sha(out/n) for n in ['descriptor_hashes.json','reference_cases.json','pilot_checks.json']})
    dump(out/'receipt.json',receipt)
    (out/'README.md').write_text('# Score-case preparation audit\n\nNumerical preparation passed:512 descriptor tables,96 training-only case banks,128 reference pools and32 fixed pilot score arrays. Independent direct-distance samples validate96 ratios. No detector benchmark or metric improvement is claimed. See receipt.json for exact source,counts,hashes and limitations.\n',encoding='utf-8')
    print(json.dumps({k:receipt[k] for k in ['status','descriptor_tables','maximum_descriptor_error','reference_case_banks','pilot_score_arrays','direct_ratio_samples','empty_positive_banks','empty_negative_banks','unrepresented_reference_instances','detector_benchmark_run']}),flush=True)


if __name__=='__main__':main()
