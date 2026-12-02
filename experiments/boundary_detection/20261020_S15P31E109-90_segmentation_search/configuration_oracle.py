"""Oracle over finite saved cut sets, never a deployable selection policy."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import subprocess
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from search import HERE,ROOT,sha,dump,table


def frontier(candidates):
    """Discard choices with fewer TP and at least as many predictions."""
    by_count={}
    for r in candidates:
        key=r['n_pred']
        if key not in by_count or r['tp']>by_count[key]['tp']:by_count[key]=r
    kept=[];best=-1
    for count in sorted(by_count):
        r=by_count[count]
        if r['tp']>best:kept.append(r);best=r['tp']
    return kept


def fractional_oracle(choices):
    """Dinkelbach finite fractional optimization of global micro F1."""
    ratio=0.;trace=[]
    for iteration in range(100):
        selected=[max(rs,key=lambda r:(2*r['tp']-ratio*(r['n_pred']+r['n_ref']),-r['n_pred'])) for rs in choices]
        numerator=2*sum(r['tp'] for r in selected)
        denominator=sum(r['n_pred']+r['n_ref'] for r in selected)
        assert denominator>0
        updated=numerator/denominator;residual=numerator-ratio*denominator
        trace.append(dict(iteration=iteration,ratio_before=ratio,ratio_after=updated,residual=residual))
        if abs(residual)<1e-10:return updated,selected,trace
        assert updated>=ratio-1e-12
        ratio=updated
    raise RuntimeError('Finite oracle did not converge')


def read(path):
    opener=gzip.open if path.suffix=='.gz' else open
    return opener(path,'rt',encoding='utf-8-sig',newline='')


def main(output_name,max_wave=30):
    out=HERE/'diagnostics'/output_name;out.mkdir(parents=True,exist_ok=False)
    baseline=json.loads((HERE/'runs/20261020_wave29_context_neighbors32/protocol.json').read_text(encoding='utf-8'))
    items={i['id']:i for i in baseline['inputs']};vids=sorted(items)
    bits={v:1<<j for j,v in enumerate(vids)};all_bits=(1<<len(vids))-1
    combined={v:[] for v in vids};source_hashes={};excluded=[];per_run=[];total_rows=0
    folders=sorted((HERE/'runs').glob('20261020_wave*'),key=lambda p:int(re.search(r'wave(\d+)',p.name)[1]))
    for folder in folders:
        if int(re.search(r'wave(\d+)',folder.name)[1])>max_wave:continue
        if not (folder/'validation.json').exists():excluded.append(dict(run=folder.name,reason='not complete'));continue
        valid=json.loads((folder/'validation.json').read_text(encoding='utf-8'))
        if valid['status']!='passed':excluded.append(dict(run=folder.name,reason='validation not passed'));continue
        protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        if len(protocol['inputs'])!=32:excluded.append(dict(run=folder.name,reason='different pilot cohort'));continue
        source_items={i['id']:i for i in protocol['inputs']}
        assert set(source_items)==set(items) and protocol['fold_by_video']==baseline['fold_by_video']
        assert all(source_items[v]['label_sha256']==items[v]['label_sha256'] and source_items[v]['video_sha256']==items[v]['video_sha256'] for v in vids)
        path=folder/'per_video_scores.csv'
        if not path.exists():path=folder/'per_video_scores.csv.gz'
        if not path.exists():excluded.append(dict(run=folder.name,reason='derived policy; no additional raw candidate table'));continue
        assert (folder/'predictions.jsonl.gz').exists()
        best={v:{} for v in vids};coverage={};count=0
        with read(path) as f:
            for r in csv.DictReader(f):
                vid=r['video_id'];assert vid in items
                assert int(float(r['fold']))==baseline['fold_by_video'][vid]
                ident=r['config_id'];mask=coverage.get(ident,0);assert not mask&bits[vid];coverage[ident]=mask|bits[vid]
                vals={k:float(r[k]) for k in ['tp','fp','fn','n_pred','n_ref']}
                assert all(np.isfinite(v) and v.is_integer() and v>=0 for v in vals.values())
                vals={k:int(v) for k,v in vals.items()}
                assert vals['n_ref']==len(items[vid]['boundaries']) and vals['tp']<=min(vals['n_ref'],vals['n_pred'])
                assert vals['fp']==vals['n_pred']-vals['tp'] and vals['fn']==vals['n_ref']-vals['tp']
                actual=2*vals['tp']/max(1,vals['n_pred']+vals['n_ref'])
                assert abs(actual-float(r['f1']))<1e-10
                candidate=dict(source_run=folder.name,config_id=ident,video_id=vid,**vals)
                old=best[vid].get(vals['n_pred'])
                if old is None or vals['tp']>old['tp']:best[vid][vals['n_pred']]=candidate
                count+=1
        assert all(mask==all_bits for mask in coverage.values())
        assert count==32*len(coverage)
        choices=[frontier(list(best[v].values())) for v in vids]
        score,chosen,trace=fractional_oracle(choices)
        per_run.append(dict(run=folder.name,saved_rows=count,configurations=len(coverage),oracle_f1=score,
            oracle_tp=sum(r['tp'] for r in chosen),oracle_n_pred=sum(r['n_pred'] for r in chosen),iterations=len(trace)))
        for vid,rs in zip(vids,choices):combined[vid].extend(rs)
        source_hashes[folder.name]=dict(protocol_sha256=sha(folder/'protocol.json'),validation_sha256=sha(folder/'validation.json'),score_path=path.name,score_sha256=sha(path))
        total_rows+=count
    choices=[frontier(combined[v]) for v in vids]
    score,selected,trace=fractional_oracle(choices)
    by_run=defaultdict(dict)
    for r in selected:by_run[r['source_run']][r['config_id'],r['video_id']]=r
    checked=0;witness_hashes={}
    for run,wanted in by_run.items():
        path=HERE/'runs'/run/'predictions.jsonl.gz';found={}
        with gzip.open(path,'rt',encoding='utf-8') as f:
            for line in f:
                r=json.loads(line);key=r['config_id'],r['video_id']
                if key in wanted:
                    assert key not in found;found[key]=r['times_s']
        assert set(found)==set(wanted)
        for key,row in wanted.items():
            i=items[row['video_id']];times=np.asarray(found[key]);truth=np.asarray([b['time_s'] for b in i['boundaries']])
            assert np.isfinite(times).all() and np.all(times>0) and np.all(times<i['duration_s'])
            assert np.array_equal(times,np.unique(times))
            feasible=abs(truth[:,None]-times[None,:])<=1+1e-9
            tp=int((maximum_bipartite_matching(csr_matrix(feasible),perm_type='column')>=0).sum())
            assert tp==row['tp'] and len(times)==row['n_pred']
            row['times_s']=times.tolist();checked+=1
        witness_hashes[run]=sha(path)
    assert checked==32
    assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in items.values())
    table(out/'per_run_oracles.csv',per_run);dump(out/'selected_oracle_witness.json',selected);dump(out/'optimization_trace.json',trace)
    result=dict(status='passed',oracle_f1=score,oracle_tp=sum(r['tp'] for r in selected),oracle_n_pred=sum(r['n_pred'] for r in selected),n_ref=sum(r['n_ref'] for r in selected),
        included_runs=len(source_hashes),saved_score_rows=total_rows,excluded_runs=excluded,selected_witnesses_independently_checked=checked,
        algorithm='Pareto reduction and Dinkelbach exact finite fractional micro-F1 optimization,one whole saved configuration per video; global residual certificate in trace',
        source_hashes=source_hashes,witness_prediction_hashes=witness_hashes,code_sha256=sha(Path(__file__)),
        code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),model_calls=0,paid_calls=0,
        scope='Oracle uses query GT for selection; not deployable performance. Exact only over compatible completed saved score tables up to the declared wave limit. Does not bound new cut combinations,other algorithms or unseen data.')
    dump(out/'receipt.json',result)
    (out/'report.md').write_text(f'''# Whole-configuration oracle: diagnostic only

**This is not a detector benchmark score.** Query GT selects a whole saved cut set separately for each video. No implementable selector is supplied. Human labels and all cut positions are unchanged.

Across {len(source_hashes)} compatible completed32-video runs and {total_rows:,} saved score rows (through wave{max_wave}), the finite-table oracle micro F1 is **{score:.1%}**, TP{result['oracle_tp']}, predictions{result['oracle_n_pred']}, reference boundaries{result['n_ref']}. See [per-run oracles](per_run_oracles.csv), [selected witnesses](selected_oracle_witness.json), [optimization certificate](optimization_trace.json) and [scope/exclusions](receipt.json).

Pareto reduction retains non-dominated TP/prediction-count choices for each video. Dinkelbach optimization maximizes the global ratio; choosing each video's best local F1 is not generally equivalent. A zero global residual certifies the finite saved-table optimum. All32 chosen witnesses were independently matched by sparse bipartite maximum-cardinality matching from their actual saved timestamps. Other table rows retain their original evaluator provenance; this analysis does not independently rematch every candidate timestamp array.

If this value is below85%, choosing one tried configuration per video cannot attain85% within this finite table. This does not rule out mixing/refining cuts,new feature processing or other methods. An oracle above85% would likewise not prove a practical selector can attain it. The videos remain development-exposed,not an independent final evaluation. No new model calls or paid calls.
''',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['source_hashes','witness_prediction_hashes','excluded_runs']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-name',required=True);p.add_argument('--max-wave',type=int,default=30);a=p.parse_args();main(a.output_name,a.max_wave)
