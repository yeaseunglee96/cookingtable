"""Published W59 score-support bottlenecks; GT-assisted diagnostics never inference."""
import json
from collections import Counter
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump,table,match
from compare_runs import read_run
from query_score_archive import QueryScoreArchive
from gated_appearance_saved_model import SavedGatedAppearanceBoundaries
from multiscale_fusion_sources import source_names
from relative_context import select_positive_candidates
from selected_tolerance_diagnostic import greedy_count,graph_count
from frequency_assignment_bounds import assignment_bounds


def main():
    root=HERE/'runs/20261021_wave59_gated_appearance32';out=HERE/'diagnostics/20261021_w59_boundary_support_v2'
    assert not out.exists()
    prior=HERE/'pipeline_receipts/20261021_w59_support_v1.json'
    failed=json.loads(prior.read_text(encoding='utf-8'));assert failed['status']=='failed'
    assert 'UnicodeDecodeError' in (HERE/failed['stderr']).read_text(encoding='utf-8')
    sources=source_names('audit_gated_appearance_support_v2.py','GATED_APPEARANCE_SUPPORT_PROTOCOL.md','GATED_APPEARANCE_SUPPORT_RECOVERY_PROTOCOL.md')
    for name in sources:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit diagnostic source before execution'
    source_hashes={n:sha(HERE/n) for n in sources}
    pubpath=root/'publication_validation.json';pub=json.loads(pubpath.read_text(encoding='utf-8'));assert pub['status']=='passed'
    protocol=json.loads((root/'protocol.json').read_text(encoding='utf-8'));archive=QueryScoreArchive(protocol['config']['score_archive_run'])
    model=SavedGatedAppearanceBoundaries(archive,protocol['config'],root)
    inputs={};rows=[];support=[]
    for name in ['protocol.json','gated_appearance_curves.jsonl.gz','gated_appearance_curve_validation.json','gated_appearance_prediction_validation.json']:
        assert pub['artifact_hashes'][name]==sha(root/name);inputs[name]=sha(root/name)
    for short in ['', 'p','s','r']:
        folder=root/short;policy=short or 'main'
        for n in ['protocol.json','selected_by_fold.json','crossfit_per_video_scores.csv','predictions.jsonl.gz']:
            path=folder/n;assert pub['artifact_hashes'][path.relative_to(root).as_posix()]==sha(path);inputs[path.relative_to(root).as_posix()]=sha(path)
        current,items,cv,saved=read_run(folder);assert current['inputs']==protocol['inputs'] and current['fold_by_video']==protocol['fold_by_video']
        choices=json.loads((folder/'selected_by_fold.json').read_text(encoding='utf-8'));specs={r['fold']:r['configuration'] for r in choices if r['objective']=='boundary_f1'}
        for row in cv:
            if row['objective']!='boundary_f1':continue
            vid=row['video_id'];fold=protocol['fold_by_video'][vid];spec=specs[fold];resolved=model.resolved(fold,spec)
            anchors=archive.anchors[fold,vid];score=model.score(fold,vid,spec);positive=anchors[score>resolved['score_floor']]
            cap=None if resolved['cap_per_min'] is None else int(np.ceil(items[vid]['duration_s']/60*resolved['cap_per_min']))
            pred=saved[row['config_id'],vid];np.testing.assert_array_equal(select_positive_candidates(anchors,score,resolved['spacing_s'],resolved['score_floor'],cap),pred)
            truth=[b['time_s'] for b in items[vid]['boundaries']];pairs,_=match(pred,truth,1);assert len(pairs)==row['tp'];nominal={g for g,p in pairs}
            edges=[(p,g) for p,t in enumerate(pred) for g,r in enumerate(truth) if abs(t-r)<=1+1e-9]
            counts=[]
            for stage,times in [('all_anchors',anchors),('positive_utility',positive),('selected',pred)]:
                tp=greedy_count(times,truth,1);assert tp==graph_count(times,truth,1);counts.append(tp)
                support.append(dict(policy=policy,video_id=vid,stage=stage,candidates=len(times),maximum_tp=tp,n_ref=len(truth)))
            assert counts[0]>=counts[1]>=counts[2]==row['tp']
            for g,b in enumerate(items[vid]['boundaries']):
                t=b['time_s'];ids=np.flatnonzero(abs(anchors-t)<=1+1e-9);bounds=assignment_bounds(len(pred),len(truth),edges,{g})
                assert bounds['tp']==row['tp'] and bounds['minimum_hits']<=int(g in nominal)<=bounds['maximum_hits']
                near_selected=[float(x) for x in pred if abs(x-t)<=1+1e-9]
                state='no_anchor' if len(ids)==0 else 'all_nearby_scores_at_or_below_floor' if not np.any(score[ids]>resolved['score_floor']) else 'positive_candidate_without_selected_neighbor' if not near_selected else 'selected_neighbor_matching_ambiguous' if bounds['minimum_hits']!=bounds['maximum_hits'] else 'selected_neighbor_certain_hit' if bounds['minimum_hits'] else 'selected_neighbor_unmatched_in_all_maximum_matchings'
                rows.append(dict(policy=policy,video_id=vid,reference_index=g,time_s=t,label=b['raw_label'],state=state,nominal_hit=g in nominal,minimum_hit=bounds['minimum_hits'],maximum_hit=bounds['maximum_hits'],anchors_within_1s=len(ids),positive_anchors_within_1s=int(np.sum(score[ids]>resolved['score_floor'])),maximum_nearby_score=None if not len(ids) else float(score[ids].max()),score_floor=resolved['score_floor'],selected_neighbors=near_selected,configuration=spec))
    assert len(rows)==1676 and len(support)==384
    summary=[]
    for policy in ['main','p','s','r']:
        for stage in ['all_anchors','positive_utility','selected']:
            values=[r for r in support if r['policy']==policy and r['stage']==stage];tp=sum(r['maximum_tp'] for r in values);assert sum(r['n_ref'] for r in values)==419
            summary.append(dict(policy=policy,stage=stage,candidates=sum(r['candidates'] for r in values),maximum_tp=tp,reference_boundaries=419,gt_assisted_best_subset_f1=2*tp/(tp+419),target85_support_possible=23*tp>=17*419))
    out.mkdir();dump(out/'per_boundary.json',rows);table(out/'per_video_support.csv',support);dump(out/'summary.json',summary)
    states={p:dict(Counter(r['state'] for r in rows if r['policy']==p)) for p in ['main','p','s','r']};dump(out/'state_counts.json',states)
    lines=['# W59 boundary support audit','','Posthoc diagnostic on published main/p/s and explicitly posthoc r F1-selected policies. Exact saved decoder replay; independent graph/greedy maximum-cardinality counts for anchors,positive-utility anchors and selected cuts. Perfect GT-assisted pruning ceilings discard decoder spacing/cap and all false positives,so they are optimistic upper bounds,not detector results or inference inputs. A low ceiling applies only to the frozen score/floor of that policy;new cues or thresholds may differ. No query GT density/count/timing enters inference. Individual hit ranges account for all maximum-TP matchings. Structural categories describe nearby scores and selected times,not causal attribution. No new frame inspection,relabelling,inference or independent generalization claim.','','| Policy | Candidate stage | Reachable GT | GT-assisted subset F1 ceiling |','|---|---|---:|---:|']
    for r in summary:lines.append(f"| {r['policy']} | {r['stage']} | {r['maximum_tp']}/419 | {100*r['gt_assisted_best_subset_f1']:.3f}% |")
    lines+=['','Structural per-reference counts:','',json.dumps(states,indent=2),''];(out/'README.md').write_text('\n'.join(lines),encoding='utf-8')
    assert all(sha(HERE/n)==h for n,h in source_hashes.items())
    dump(out/'receipt.json',dict(status='passed_posthoc_score_support_diagnostic_only',prior_failed_execution_sha256=sha(prior),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),publication_sha256=sha(pubpath),source_hashes=source_hashes,input_hashes=inputs,per_boundary_rows=1676,per_video_support_rows=384,outputs={n:sha(out/n) for n in ['per_boundary.json','per_video_support.csv','summary.json','state_counts.json','README.md']},paid_calls=0,detector_benchmark_run=False))
    print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
