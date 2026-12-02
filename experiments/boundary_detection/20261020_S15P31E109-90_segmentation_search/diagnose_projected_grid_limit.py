"""Independent all-output counts and exact GT-assisted whole-config routing limit."""
from datetime import datetime,timezone
from fractions import Fraction
import csv
import gzip
import json
import math
from pathlib import Path
import subprocess
import networkx as nx
from search import HERE,ROOT,sha,dump,table
from selected_tolerance_diagnostic import greedy_count
from hybrid_routing_bounds import fractional_route


def main():
    folder=HERE/'runs/20261021_wave56_projected_paths32';out=HERE/'diagnostics/20261021_w56_grid_limit_v1';out.mkdir(exist_ok=False)
    protocol=json.loads((folder/'protocol.json').read_text());items={r['id']:r for r in protocol['inputs']}
    assert json.loads((folder/'validation.json').read_text())['status']=='passed'
    with (folder/'per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    lookup={(r['config_id'],r['video_id']):r for r in rows};assert len(rows)==len(lookup)==28288
    experts={v:{} for v in items};checks=[]
    with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id'];saved=lookup[key];truth=[b['time_s'] for b in items[r['video_id']]['boundaries']];pred=r['times_s'];graph=nx.Graph()
            for i,t in enumerate(pred):
                for j,g in enumerate(truth):
                    if abs(t-g)<=1+1e-9:graph.add_edge(('p',i),('g',j))
            matching=nx.bipartite.maximum_matching(graph,top_nodes={n for n in graph if n[0]=='p'});tp=len(matching)//2
            assert tp==greedy_count(pred,truth,1)==int(float(saved['tp']))
            npred,nref=len(pred),len(truth);assert (npred-tp,nref-tp)==tuple(int(float(saved[k])) for k in ['fp','fn'])
            assert math.isclose(2*tp/(npred+nref),float(saved['f1']),abs_tol=1e-12,rel_tol=0)
            experts[r['video_id']][r['config_id']]=dict(tp=tp,n_pred=npred,n_ref=nref)
            checks.append(dict(config_id=r['config_id'],video_id=r['video_id'],tp=tp,n_pred=npred,n_ref=nref))
    assert len(checks)==28288 and all(len(v)==884 for v in experts.values())
    vids=sorted(items);result=fractional_route([experts[v] for v in vids]);assert result['n_ref']==419 and result['history'][-1]['integer_residual']==0
    # Independent exact target certificate:at F1>=.85,23TP-17FP>=17G.
    witness=[]
    for vid in vids:
        value,name=max((23*r['tp']-17*(r['n_pred']-r['tp']),name) for name,r in experts[vid].items())
        witness.append(dict(video_id=vid,config_id=name,target_coefficient=value,**experts[vid][name]))
    threshold_max=sum(r['target_coefficient'] for r in witness);required=17*419
    assert (threshold_max>=required)==(result['f1']>=Fraction(85,100))
    route=[dict(video_id=v,config_id=k,**experts[v][k]) for v,k in zip(vids,result['choices'])]
    table(out/'all_boundary_counts.csv',checks);dump(out/'routing_witness.json',route);dump(out/'target85_witness.json',witness)
    proof=dict(status='passed_oracle_diagnostic_only',created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in ['diagnose_projected_grid_limit.py','hybrid_routing_bounds.py','selected_tolerance_diagnostic.py']},input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','configurations.json','per_video_scores.csv','predictions.jsonl.gz']},
        all_boundary_rows_independently_checked=28288,matching='Independent Hopcroft-Karp plus sorted1Dgreedy for every saved output',oracle_f1=float(result['f1']),exact_f1_fraction=[result['f1'].numerator,result['f1'].denominator],oracle_tp=result['tp'],oracle_n_pred=result['n_pred'],n_ref=419,fractional_history=result['history'],target85_maximum_coefficient=threshold_max,target85_required_coefficient=required,target85_deficit=required-threshold_max,
        outputs={n:sha(out/n) for n in ['all_boundary_counts.csv','routing_witness.json','target85_witness.json']},detector_benchmark_run=False,paid_calls=0,
        scope='GT-assisted choice of one whole saved W56 configuration per video. Not detector performance or a learned routing rule. Limits only these884saved outputs,not new timestamps,boundary-wise combinations or new score/config families. No oracle choices/counts may enter inference.')
    dump(out/'receipt.json',proof)
    (out/'README.md').write_text('# W56 whole-output selection oracle\n\nAll28288saved boundary counts independently checked by Hopcroft-Karp and1Dgreedy. Even a GT-assisted choice of one of884saved configurations per video is bounded at'+format(100*proof['oracle_f1'],'.4f')+'%micro F1. This is an oracle diagnostic,not detector performance. Exact rational and independent85%target certificates and witnesses are recorded. No oracle choices/counts enter inference. This ceiling does not cover boundary-level combinations or new score/config families.\n',encoding='utf-8')
    print(json.dumps({k:proof[k] for k in ['status','all_boundary_rows_independently_checked','oracle_f1','oracle_tp','oracle_n_pred','target85_maximum_coefficient','target85_required_coefficient','target85_deficit']}),flush=True)


if __name__=='__main__':main()
