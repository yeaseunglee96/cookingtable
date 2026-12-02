"""GT-assisted subset limits for unions of saved selected outputs;never inference."""
import json
import math
import subprocess
from datetime import datetime,timezone
from pathlib import Path
import networkx as nx
from search import HERE,ROOT,sha,dump,table
from compare_runs import read_run
from selected_tolerance_diagnostic import greedy_count


def cardinality(pred,truth):
    graph=nx.Graph()
    for i,t in enumerate(pred):
        for j,g in enumerate(truth):
            if abs(t-g)<=1+1e-9:graph.add_edge(('p',i),('g',j))
    matching=nx.bipartite.maximum_matching(graph,top_nodes={n for n in graph if n[0]=='p'})
    pairs=sorted((n[1],v[1]) for n,v in matching.items() if n[0]=='p')
    assert len(pairs)==greedy_count(pred,truth,1)
    return pairs


def main():
    out=HERE/'diagnostics/20261021_w57_selected_union_limit_v1';out.mkdir(exist_ok=False)
    old=HERE/'runs/20261021_wave56_projected_paths32';current=HERE/'runs/20261021_wave57_temporal_boundaries32'
    publication=json.loads((old/'publication_validation.json').read_text());assert publication['status']=='passed'
    source=json.loads((HERE/'pipeline_receipts/20261021_wave57_temporal_boundaries32_validation_launch.json').read_text())
    assert source['status']=='producer_terminal_independent_checks_verified_live_review_pending'
    assert all(sha(current/n)==h for n,h in source['producer_artifact_hashes'].items())
    specs=[('prior_point_high',old/'r',None),('temporal_main',current,None)]
    conditions=json.loads((current/'family_conditions/receipt.json').read_text())['family_configurations']
    specs += [(v,current/'family_conditions',v) for v in sorted(conditions) if v!='regrid_joint75']
    predictions={};inputs={};checks=[];canonical=None;folds=None
    for name,folder,variant in specs:
        protocol,items,rows,saved=read_run(folder,variant)
        if canonical is None:canonical=items;folds=protocol['fold_by_video']
        assert items==canonical and protocol['fold_by_video']==folds
        inputs[name]={n:sha(folder/n) for n in ['protocol.json','selected_by_fold.json','crossfit_per_video_scores.csv','predictions.jsonl.gz']}
        if name=='prior_point_high':
            for n,h in inputs[name].items():assert publication['artifact_hashes']['r/'+n]==h
        predictions[name]={}
        for row in rows:
            if row['objective']!='boundary_f1':continue
            vid=row['video_id'];pred=saved[row['config_id'],vid];truth=[b['time_s'] for b in items[vid]['boundaries']]
            pairs=cardinality(pred,truth);tp=len(pairs)
            assert (tp,len(pred)-tp,len(truth)-tp)==tuple(int(row[k]) for k in ['tp','fp','fn'])
            assert math.isclose(2*tp/(len(pred)+len(truth)),row['f1'],abs_tol=1e-12,rel_tol=0)
            predictions[name][vid]=pred;checks.append(dict(policy=name,video_id=vid,tp=tp,n_pred=len(pred),n_ref=len(truth)))
        assert len(predictions[name])==32
    newer=[n for n in predictions if n not in ['prior_point_high','temporal_main']]
    groups={n:['prior_point_high',n] for n in ['temporal_main']+newer}
    groups['main_plus_predeclared_p_s']=['prior_point_high','temporal_main','positioned/augmented/proposals','sorted/augmented/proposals']
    groups['all_new_conditions_plus_prior']=['prior_point_high']+newer
    summaries=[];witnesses=[]
    for name,policies in groups.items():
        total=0;union_candidates=0
        for vid,item in sorted(canonical.items()):
            union=sorted({t for policy in policies for t in predictions[policy][vid]});truth=[b['time_s'] for b in item['boundaries']]
            pairs=cardinality(union,truth);total+=len(pairs);union_candidates+=len(union)
            witnesses.append(dict(union=name,video_id=vid,policies=policies,candidate_times_s=union,
                reference_times_s=truth,maximum_tp=len(pairs),matching_pairs= pairs))
        # Keeping just a maximum-cardinality matching's predicted endpoints attains
        # this bound with GT access;adding any other prediction cannot improve F1.
        bound=2*total/(total+419)
        summaries.append(dict(union=name,policies=policies,maximum_tp=total,reference_boundaries=419,
            saved_union_candidates=union_candidates,gt_assisted_best_subset_f1=bound,
            target85_support_possible=23*total>=17*419,minimum_tp_for_target85=310))
    assert len(checks)==448 and len(summaries)==15 and len(witnesses)==480
    assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in canonical.values())
    table(out/'selected_counts.csv',checks);dump(out/'subset_bounds.json',summaries);dump(out/'matching_witnesses.json',witnesses)
    names=['diagnose_temporal_selected_unions.py','compare_runs.py','selected_tolerance_diagnostic.py']
    text=['# W57 selected-output union limits','',
        'These are GT-assisted best-subset ceilings,not detector scores. Each union uses saved F1-selected predictions only. A maximum-cardinality matching certifies M reachable references;perfect GT-assisted removal of every unmatched prediction yields at most2M/(419+M). Independent graph and sorted greedy counts agree. No oracle cut/count/choice may enter inference.',
        'The limits cover these timestamp unions only,not the full score curves,unselected configurations,new boundaries,or joint interval-energy decoding. Same-cohort development exposure remains explicit.','',
        '| Saved union | Reachable references | GT-assisted best-subset F1 ceiling | 85% support possible |','|---|---:|---:|---|']
    for r in summaries:text.append(f"| {r['union']} | {r['maximum_tp']}/419 | {100*r['gt_assisted_best_subset_f1']:.4f}% | {r['target85_support_possible']} |")
    (out/'README.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    proof=dict(status='passed_oracle_diagnostic_only',created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},input_hashes=inputs,source_producer_binding_sha256=sha(HERE/'pipeline_receipts/20261021_wave57_temporal_boundaries32_validation_launch.json'),
        selected_policy_rows_independently_checked=len(checks),unions=len(summaries),video_unions=len(witnesses),
        outputs={n:sha(out/n) for n in ['selected_counts.csv','subset_bounds.json','matching_witnesses.json','README.md']},
        detector_benchmark_run=False,paid_calls=0,scope='GT-assisted candidate-subset limits only. No oracle outputs enter inference;not a generalization result or a bound on new scores/decoders.')
    dump(out/'receipt.json',proof);print(json.dumps(summaries),flush=True)


if __name__=='__main__':main()
