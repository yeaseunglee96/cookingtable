"""Exact hard-routing and prune-only oracle bounds on fixed published policies."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import time
import networkx as nx
from search import HERE,ROOT,sha,dump,table
from compare_runs import read_run
from selected_tolerance_diagnostic import greedy_count
from hybrid_routing_bounds import fractional_route,count_dp_route


def main():
    out=HERE/'diagnostics/20261020_hybrid_feasibility_v1';out.mkdir(exist_ok=False);start=time.perf_counter()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    current=HERE/'runs/20261020_wave53_reciprocal_profiles32';published=json.loads((current/'publication_validation.json').read_text());assert published['status']=='passed'
    protocol=json.loads((current/'protocol.json').read_text())
    old=HERE/'runs/20261020_wave42_joint_profiles32/j';assert all(sha(old/n)==h for n,h in protocol['content_features']['frozen_source_hashes'].items())
    assert json.loads((old.parent/'publication_validation.json').read_text())['status']=='passed'
    sources=[('old',old,None)]+[(m,current/'family_conditions',m) for m in ['one_way','reverse1','reverse3','reverse7']]
    experts={};predictions={};inputs={};common=None
    for method,folder,variant in sources:
        p,items,rows,pred=read_run(folder,variant)
        assert p['inputs']==protocol['inputs'] and p['fold_by_video']==protocol['fold_by_video']
        if common is None:common=items
        assert items==common
        inputs[method]={n:sha(folder/n) for n in ['protocol.json','crossfit_per_video_scores.csv','selected_by_fold.json','predictions.jsonl.gz']}
        if method!='old':assert all(published['artifact_hashes']['family_conditions/'+n]==h for n,h in inputs[method].items())
        for objective in ['boundary_f1','interval_iou']:
            name=method+'/'+objective;experts[name]={};predictions[name]={}
            for row in [r for r in rows if r['objective']==objective]:
                vid=row['video_id'];times=pred[row['config_id'],vid];truth=[r['time_s'] for r in items[vid]['boundaries']];graph=nx.Graph()
                for i,t in enumerate(times):
                    for j,ref in enumerate(truth):
                        if abs(t-ref)<=1+1e-9:graph.add_edge(('p',i),('g',j))
                tp=len(nx.max_weight_matching(graph,maxcardinality=True));assert tp==greedy_count(times,truth,1)
                assert tp==row['tp'] and len(times)==row['n_pred'] and len(truth)==row['n_ref']
                assert abs(2*tp/(len(times)+len(truth))-row['f1'])<=1e-12
                experts[name][vid]=dict(tp=tp,n_pred=len(times),n_ref=len(truth));predictions[name][vid]=times
            assert len(experts[name])==32
    vids=sorted(common);groups=[('two_F1',['old/boundary_f1','reverse1/boundary_f1']),
        ('five_F1',[m+'/boundary_f1' for m in ['old','one_way','reverse1','reverse3','reverse7']]),('ten_both',sorted(experts))]
    summaries=[];routing={};unions={}
    for name,methods in groups:
        video_stats=[{m:experts[m][vid] for m in methods} for vid in vids]
        exact=fractional_route(video_stats);dp=count_dp_route(video_stats);assert exact['f1']==dp['f1']
        assert exact['n_ref']==dp['n_ref']==419
        routing[name]=dict(methods=methods,fraction_numerator=exact['f1'].numerator,fraction_denominator=exact['f1'].denominator,
            tp=exact['tp'],n_pred=exact['n_pred'],n_ref=419,integer_residual=exact['history'][-1]['integer_residual'],
            fractional_history=exact['history'],fractional_witness=[dict(video_id=vid,method=m,**experts[m][vid]) for vid,m in zip(vids,exact['choices'])],
            count_dp_witness=[dict(video_id=vid,method=m,**experts[m][vid]) for vid,m in zip(vids,dp['choices'])],
            count_dp_state_counts=dp['state_counts'],count_dp_final_frontier=dp['frontier'])
        supported=0;positions=0;union_witness=[]
        for vid in vids:
            times=sorted({t for m in methods for t in predictions[m][vid]});truth=[r['time_s'] for r in common[vid]['boundaries']];graph=nx.Graph()
            for i,t in enumerate(times):
                for j,ref in enumerate(truth):
                    if abs(t-ref)<=1+1e-9:graph.add_edge(('p',i),('g',j))
            pairs=[]
            for a,b in nx.max_weight_matching(graph,maxcardinality=True):
                i,j=(a[1],b[1]) if a[0]=='p' else (b[1],a[1]);pairs.append((i,j))
            pairs.sort();assert len(pairs)==greedy_count(times,truth,1)
            assert len({i for i,j in pairs})==len({j for i,j in pairs})==len(pairs)
            assert all(abs(times[i]-truth[j])<=1+1e-9 for i,j in pairs)
            supported+=len(pairs);positions+=len(times)
            union_witness.append(dict(video_id=vid,candidate_times=times,reference_times=truth,matching_indices=pairs))
        unions[name]=dict(methods=methods,maximum_tp=supported,n_ref=419,positions=positions,witnesses=union_witness)
        summaries.append(dict(expert_set=name,experts=len(methods),hard_routing_oracle_f1=float(exact['f1']),hard_routing_tp=exact['tp'],hard_routing_predictions=exact['n_pred'],
            union_positions=positions,union_maximum_tp=supported,prune_only_oracle_f1=2*supported/(supported+419),
            prune_only_can_reach_85pct=(40*supported>=17*(supported+419))))
    assert all(sha(ROOT/r['label'])==r['label_sha256'] for r in common.values())
    table(out/'summary.csv',summaries);dump(out/'routing_certificates.json',routing);dump(out/'union_matching_witnesses.json',unions)
    lines=['# Existing-policy routing/pruning feasibility:oracle bounds only','',
        'Same32development-exposed videos/419unchanged human boundaries. All values below use GT and are upper bounds,not detector performance. Hard routing chooses one whole saved policy per video. Pruning chooses arbitrary timestamp subsets from the exact union,ignoring scores,spacing and caps. Neither allows new timestamps.','',
        '| Fixed expert set | Policies | Exact hard-routing F1 upper | Union timestamps | Union maximum TP | Relaxed prune-only F1 upper | 85% possible under pruning relaxation? |','|---|---:|---:|---:|---:|---:|---|']
    for r in summaries:lines.append(f"| {r['expert_set']} | {r['experts']} | {100*r['hard_routing_oracle_f1']:.4f}% | {r['union_positions']} | {r['union_maximum_tp']} | {100*r['prune_only_oracle_f1']:.4f}% | {r['prune_only_can_reach_85pct']} |")
    lines+=['',
        'Exact rational fractional optimization agrees with an independent prediction-count DP. Every source policy metric row and union graph cardinality is independently checked by NetworkX and sorted1Dgreedy matching. Routing and matching witnesses are saved. This does not prove any deployable score can attain these bounds.','',
        'At least310TP are needed for85%even with0FP. Five F1-selected policies supply only309matchable boundaries,so hard routing or dropping cuts from those predictions cannot meet85%. Including IoU-selected policies supplies345matchable boundaries;the relaxed90.31%ceiling leaves mathematical room,but selecting those boundaries with few false positives remains unsolved. Do not use the oracle assignments/counts as prospective inputs.','',
        'These conclusions apply only to the listed published fixed policies,not all prior configurations,new timestamps or new features. They rule out routing alone as the complete85%solution while leaving boundary-level combinations worth testing. Human density remains fixed. No new model/encoder/head,inference,video decode or paid API call.','']
    (out/'README.md').write_text('\n'.join(lines),encoding='utf-8')
    names=['diagnose_hybrid_feasibility.py','hybrid_routing_bounds.py','test_hybrid_routing_bounds.py','HYBRID_FEASIBILITY_PROTOCOL.md','compare_runs.py','selected_tolerance_diagnostic.py']
    dump(out/'receipt.json',dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=commit,source_hashes={n:sha(HERE/n) for n in names},input_hashes=inputs,
        source_publication_sha256=sha(current/'publication_validation.json'),source_policies=10,source_policy_metric_rows_checked=320,oracle_sets=3,
        source_groups=22,videos=32,references=419,outputs={n:sha(out/n) for n in ['summary.csv','routing_certificates.json','union_matching_witnesses.json','README.md']},
        seconds=time.perf_counter()-start,model_calls=0,paid_calls=0,new_detector_predictions=0,completed_detector_benchmark=False,
        scope='GT-assisted exact limits on routing/pruning the specified fixed expert outputs. Not detector results or generalization;never use oracle choices for scoring.'))
    print(json.dumps(dict(status='passed',summaries=summaries)))


if __name__=='__main__':main()
