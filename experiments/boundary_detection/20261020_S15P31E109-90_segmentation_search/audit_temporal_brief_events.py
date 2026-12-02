"""Posthoc audit of four previously published brief-action scenes;no new detector."""
import gzip
import json
import subprocess
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump,table,match
from query_score_archive import QueryScoreArchive
from compare_runs import read_run
from frequency_assignment_bounds import assignment_bounds
from border_change_model import FrozenJointControls
from relative_context import select_positive_candidates


def main():
    root=HERE/'runs/20261021_wave57_temporal_boundaries32';out=HERE/'diagnostics/20261021_w57_brief_event_audit_v1';out.mkdir(exist_ok=False)
    proof=json.loads((root/'temporal_boundary_curve_validation.json').read_text());assert proof['status']=='passed'
    assert all(sha(root/n)==h for n,h in proof['input_hashes'].items())
    protocol=json.loads((root/'protocol.json').read_text());archive=QueryScoreArchive(protocol['config']['score_archive_run']);controls=FrozenJointControls(archive,protocol['config'])
    cases=[('dccab305e722',31.,''),('e65db103d9c6',121.154,'p'),('07562391322b',71.,'s'),('cd3537d8be76',199.5,'r')]
    prior=HERE/'runs/20261021_wave56_projected_paths32';published=json.loads((prior/'publication_validation.json').read_text());assert published['status']=='passed'
    historical={}
    for vid,t,short in cases:
        path=prior/short/'visual_cases.json';name=path.relative_to(prior).as_posix();assert published['artifact_hashes'][name]==sha(path)
        assert any(r['video_id']==vid and r['reference_time_s']==t for r in json.loads(path.read_text()))
        historical[name]=sha(path)
    curves={}
    with gzip.open(root/'temporal_boundary_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['outer_fold'],r['video_id'],r['view'],r['half_width_s']
            if any(r['video_id']==v and r['outer_fold']==archive.protocol['fold_by_video'][v] for v,_,_ in cases):curves[key]=r
    methods=[('automatic',root,None),('positioned/augmented/proposals',root/'family_conditions','positioned/augmented/proposals'),('sorted/augmented/proposals',root/'family_conditions','sorted/augmented/proposals')]
    rows=[];candidate_rows=[];inputs={}
    for name,folder,variant in methods:
        _,items,cv,predictions=read_run(folder,variant);selection=json.loads((folder/'selected_by_fold.json').read_text())
        selected={r['fold']:r['configuration'] for r in selection if r['objective']=='boundary_f1' and (variant is None or r['variant']==variant)}
        inputs[name]={n:sha(folder/n) for n in ['protocol.json','selected_by_fold.json','crossfit_per_video_scores.csv','predictions.jsonl.gz']}
        for vid,t,_ in cases:
            fold=protocol['fold_by_video'][vid];anchors=archive.anchors[fold,vid];spec=selected[fold];resolved=controls.resolved(fold,spec)
            base=None if spec['base_objective'] is None else controls.score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']))
            if spec['family']=='temporal_boundary':
                raw=curves[fold,vid,spec['view'],spec['half_width_s']];cue=np.asarray(raw['scores'][spec['positive_mode']+'/'+spec['negative_mode']]);w=spec['cue_weight'];score=cue.copy() if base is None else (1-w)*base+w*cue
            else:score=base;cue=None
            row=next(r for r in cv if r['objective']=='boundary_f1' and r['video_id']==vid);pred=predictions[row['config_id'],vid]
            cap=None if resolved['cap_per_min'] is None else int(np.ceil(items[vid]['duration_s']/60*resolved['cap_per_min']))
            np.testing.assert_array_equal(select_positive_candidates(anchors,score,resolved['spacing_s'],resolved['score_floor'],cap),pred)
            truth=[b['time_s'] for b in items[vid]['boundaries']];target=truth.index(t);edges=[(p,g) for p,x in enumerate(pred) for g,r in enumerate(truth) if abs(x-r)<=1+1e-9]
            bound=assignment_bounds(len(pred),len(truth),edges,{target});pairs,_=match(pred,truth,1);assert len(pairs)==bound['tp']==row['tp']
            nearby=np.flatnonzero(abs(anchors-t)<=1+1e-9);selected_near=[x for x in pred if abs(x-t)<=1+1e-9]
            rows.append(dict(policy=name,video_id=vid,reference_time_s=t,label=items[vid]['boundaries'][target]['raw_label'],
                candidate_times_within_1s=anchors[nearby].tolist(),selected_times_within_1s=selected_near,
                nominal_target_hit=any(g==target for g,p in pairs),minimum_target_hit=bound['minimum_hits'],maximum_target_hit=bound['maximum_hits'],
                nearby_references=[r for r in truth if abs(r-t)<=2],configuration=spec,score_floor=resolved['score_floor'],
                max_score_within_1s=None if not len(nearby) else float(score[nearby].max())))
            for j in np.flatnonzero(abs(anchors-t)<=2+1e-9):candidate_rows.append(dict(policy=name,video_id=vid,reference_time_s=t,candidate_time_s=float(anchors[j]),
                raw_temporal_cue=None if cue is None else float(cue[j]),base_score=None if base is None else float(base[j]),
                mixed_score=float(score[j]),score_floor=resolved['score_floor'],positive_utility=bool(score[j]>resolved['score_floor']),selected=float(anchors[j]) in pred))
    assert len(rows)==12
    dump(out/'case_audit.json',rows);table(out/'candidate_utilities.csv',candidate_rows)
    lines=['# W57 published-scene boundary audit','',
        'Four scenes fixed from W56 published reviews,examined posthoc on W57main and the two predeclared temporal conditions. No new predictions/model/labels. A nearby prediction is not automatically a hit:minimum/maximum target hits range over all maximum-cardinality one-to-one matchings. Nominal assignment is separately retained. Candidate scores explain saved decoder behavior;they are not action probabilities.','',
        '| Policy | Video / reference | Candidates within1s | Selected within1s | Nominal hit | Hit range over maximum matchings |','|---|---|---|---|---|---|']
    for r in rows:lines.append(f"| {r['policy']} | {r['video_id']} / {r['reference_time_s']} | {r['candidate_times_within_1s']} | {r['selected_times_within_1s']} | {r['nominal_target_hit']} | {r['minimum_target_hit']} to {r['maximum_target_hit']} |")
    (out/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    names=['audit_temporal_brief_events.py','frequency_assignment_bounds.py','compare_runs.py','relative_context.py','border_change_model.py']
    dump(out/'receipt.json',dict(status='passed_posthoc_diagnostic_only',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},input_hashes=inputs,prior_published_case_hashes=historical,
        verified_temporal_curve_proof_sha256=sha(root/'temporal_boundary_curve_validation.json'),cases=4,policy_case_rows=12,
        outputs={n:sha(out/n) for n in ['case_audit.json','candidate_utilities.csv','README.md']},detector_benchmark_run=False,paid_calls=0,
        scope='Posthoc reuse of four published scenes;independent one-to-one target assignment ranges and saved-score decoder replay. Not new human/agent frame inspection,causal feature attribution,or independent generalization.'))
    print(json.dumps(rows),flush=True)


if __name__=='__main__':main()
