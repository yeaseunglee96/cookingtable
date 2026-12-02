"""Oracle over finite saved cut sets, never a deployable selection policy."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import math
from fractions import Fraction
from exact_configuration_oracle import exact_oracle,count_dynamic_oracle,integer_certificate
from selected_tolerance_diagnostic import greedy_count,graph_count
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


def main(output_name,max_wave=50):
    out=HERE/'diagnostics'/output_name;out.mkdir(parents=True,exist_ok=False)
    baseline=json.loads((HERE/'runs/20261020_wave29_context_neighbors32/protocol.json').read_text(encoding='utf-8'))
    items={i['id']:i for i in baseline['inputs']};vids=sorted(items)
    assert len(items)==32 and sum(len(i['boundaries']) for i in items.values())==419
    assert sum(len(i['segments']) for i in items.values())==451
    bits={v:1<<j for j,v in enumerate(vids)};all_bits=(1<<len(vids))-1
    combined={v:[] for v in vids};source_hashes={};excluded=[];per_run=[];total_rows=0
    buckets={v:{} for v in vids};previous_choices={v:[] for v in vids}
    prior_path=HERE/'diagnostics/20261020_whole_configuration_oracle_v2/receipt.json'
    prior=json.loads(prior_path.read_text(encoding='utf-8'))
    dependencies=['configuration_oracle.py','exact_configuration_oracle.py','selected_tolerance_diagnostic.py','search.py','CONFIGURATION_ORACLE_V3_PROTOCOL.md']
    protocol=dict(max_wave=max_wave,code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),code_sha256=sha(Path(__file__)),dependencies={n:sha(HERE/n) for n in dependencies},baseline_protocol_sha256=sha(HERE/'runs/20261020_wave29_context_neighbors32/protocol.json'),prior_receipt_sha256=sha(prior_path),scope='Posthoc finite-table oracle using query GT;not detector performance or a bound on new cut combinations.',model_calls=0,paid_calls=0)
    dump(out/'protocol.json',protocol)
    folders=sorted((HERE/'runs').glob('20261020_wave*'),key=lambda p:int(re.search(r'wave(\d+)',p.name)[1]))
    for folder in folders:
        if int(re.search(r'wave(\d+)',folder.name)[1])>max_wave:continue
        if not (folder/'validation.json').exists():excluded.append(dict(run=folder.name,reason='not complete'));continue
        valid=json.loads((folder/'validation.json').read_text(encoding='utf-8'))
        if valid['status']!='passed':excluded.append(dict(run=folder.name,reason='validation not passed'));continue
        if int(re.search(r'wave(\d+)',folder.name)[1])>=32:
            publication=folder/'publication_validation.json'
            if not publication.exists() or json.loads(publication.read_text(encoding='utf-8')).get('status')!='passed':
                excluded.append(dict(run=folder.name,reason='publication validation not complete'));continue
        run_protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        if len(run_protocol['inputs'])!=32:excluded.append(dict(run=folder.name,reason='different pilot cohort'));continue
        source_items={i['id']:i for i in run_protocol['inputs']}
        assert set(source_items)==set(items) and run_protocol['fold_by_video']==baseline['fold_by_video']
        assert all(source_items[v]['label_sha256']==items[v]['label_sha256'] and source_items[v]['video_sha256']==items[v]['video_sha256'] for v in vids)
        assert all(source_items[v]['source_group']==items[v]['source_group'] and source_items[v]['duration_s']==items[v]['duration_s'] for v in vids)
        assert all([b['time_s'] for b in source_items[v]['boundaries']]==[b['time_s'] for b in items[v]['boundaries']] for v in vids)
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
                assert all(math.isfinite(v) and v.is_integer() and v>=0 for v in vals.values())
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
        exact_score,chosen,trace=exact_oracle(choices)
        float_score,float_selected,_=fractional_oracle(choices)
        assert Fraction(2*sum(r['tp'] for r in float_selected),sum(r['n_pred']+r['n_ref'] for r in float_selected))==exact_score
        assert abs(float_score-float(exact_score))<=1e-14
        score=float(exact_score)
        per_run.append(dict(run=folder.name,saved_rows=count,configurations=len(coverage),oracle_f1=score,
            oracle_tp=sum(r['tp'] for r in chosen),oracle_n_pred=sum(r['n_pred'] for r in chosen),iterations=len(trace)))
        for vid,rs in zip(vids,choices):
            combined[vid].extend(rs)
            if folder.name in prior['source_hashes']:previous_choices[vid].extend(rs)
            for n,row in best[vid].items():
                if n not in buckets[vid] or row['tp']>buckets[vid][n]['tp']:buckets[vid][n]=row
        source_hashes[folder.name]=dict(protocol_sha256=sha(folder/'protocol.json'),validation_sha256=sha(folder/'validation.json'),score_path=path.name,score_sha256=sha(path))
        if int(re.search(r'wave(\d+)',folder.name)[1])>=32:source_hashes[folder.name]['publication_sha256']=sha(folder/'publication_validation.json')
        if folder.name in prior['source_hashes']:
            assert all(source_hashes[folder.name][k]==v for k,v in prior['source_hashes'][folder.name].items())
        total_rows+=count
        print(json.dumps(dict(event='oracle_run_read',run=folder.name,score_rows=count,total_score_rows=total_rows)),flush=True)
    choices=[frontier(combined[v]) for v in vids]
    exact_score,selected,trace=exact_oracle(choices)
    score=float(exact_score)
    full_buckets=[list(buckets[v].values()) for v in vids]
    dynamic_score,dynamic_validation=count_dynamic_oracle(full_buckets)
    float_score,float_selected,_=fractional_oracle(choices)
    assert dynamic_score==exact_score==Fraction(2*sum(r['tp'] for r in float_selected),sum(r['n_pred']+r['n_ref'] for r in float_selected))
    assert abs(float_score-score)<=1e-14
    residual,residual_by_video=integer_certificate(full_buckets,exact_score);assert residual==0
    old_score,old_selected,_=exact_oracle([frontier(previous_choices[v]) for v in vids])
    assert old_score==Fraction(2*prior['oracle_tp'],prior['oracle_n_pred']+prior['n_ref'])
    assert len(set(prior['source_hashes'])&set(source_hashes))==prior['included_runs']==25
    assert sum(r['saved_rows'] for r in per_run if r['run'] in prior['source_hashes'])==prior['saved_score_rows']==1873216
    exact_validation=dict(status='passed',oracle_fraction=[exact_score.numerator,exact_score.denominator],integer_residual=residual,residuals_by_video=dict(zip(vids,residual_by_video)),dynamic_count_validation=dynamic_validation,float_solver_agrees=True,prior_v2_fraction_reproduced=[old_score.numerator,old_score.denominator],prior_v2_rows_reproduced=1873216,scope='Integer Dinkelbach,independent count-state DP over all prediction-count TP maxima,and original floating solver agree. Equal-count lower-TP rows are dominated;not new detector performance.')
    dump(out/'exact_optimization_validation.json',exact_validation)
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
            assert tp==row['tp']==greedy_count(times,truth,1)==graph_count(times,truth,1) and len(times)==row['n_pred']
            row['times_s']=times.tolist();checked+=1
        witness_hashes[run]=sha(path)
    assert checked==32
    assert sha(Path(__file__))==protocol['code_sha256'] and all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    for run,record in source_hashes.items():
        for field,name in [('protocol_sha256','protocol.json'),('validation_sha256','validation.json'),('score_sha256',record['score_path'])]:assert sha(HERE/'runs'/run/name)==record[field]
        if 'publication_sha256' in record:assert sha(HERE/'runs'/run/'publication_validation.json')==record['publication_sha256']
    assert all(sha(HERE/'runs'/run/'predictions.jsonl.gz')==h for run,h in witness_hashes.items())
    assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in items.values())
    table(out/'per_run_oracles.csv',per_run);dump(out/'selected_oracle_witness.json',selected);dump(out/'optimization_trace.json',trace)
    result=dict(status='passed',max_wave=max_wave,oracle_f1=score,oracle_tp=sum(r['tp'] for r in selected),oracle_n_pred=sum(r['n_pred'] for r in selected),n_ref=sum(r['n_ref'] for r in selected),
        included_runs=len(source_hashes),saved_score_rows=total_rows,excluded_runs=excluded,selected_witnesses_independently_checked=checked,
        algorithm='Prediction-count TP maxima,Pareto reduction,integer Dinkelbach,independent count-state DP and floating cross-check;one whole saved cut set per video',
        source_hashes=source_hashes,witness_prediction_hashes=witness_hashes,exact_optimization_sha256=sha(out/'exact_optimization_validation.json'),protocol_sha256=sha(out/'protocol.json'),oracle_fraction=[exact_score.numerator,exact_score.denominator],witness_matching_algorithms=['SciPy sparse','NetworkX maxcardinality','sorted greedy'],code_sha256=sha(Path(__file__)),
        code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),model_calls=0,paid_calls=0,
        scope='Oracle uses query GT for selection; not deployable performance. Exact only over compatible completed saved score tables up to the declared wave limit. Does not bound new cut combinations,other algorithms or unseen data.')
    dump(out/'receipt.json',result)
    lines=['# ?? ?? ??? ?? ?? ??: ?? ??? ??','',
           f'W1~W{max_wave} ? ?? ??{len(source_hashes)}???{total_rows:,}?? ??? ??? ?? ???? ?? ??? ?? ?? ??? ???. ?? micro F1?{score:.4%},TP{result["oracle_tp"]}/??{result["oracle_n_pred"]}/??{result["n_ref"]}?. ? ??? ?? ??? ???? ?? ??? ???.','',
           '?? Dinkelbach? ? ?? ??? ??TP ?? ??,?? ???? ??? ????. ?? ?? ??? ??TP ??? ????? ?? ????? ?? ? ??. ?? ?? ???TP?? ???? ?? ??0? ????. ??? F1 ??? ?? ?? ?? ???.','',
           '???32? witness? ?? ?? ?????? ?? ?? SciPy sparse?NetworkX???greedy? ????. ??? ?? ?? ??? ?? ???? ?? ???. ?? ???????publication SHA? ? ???? ??? ????.','',
           '?? v2?25???1,873,216??594/805(73.7888%)? ?? ?? ??? ????. ?? ??? ?? ??? ???? ??? ???.','',
           '85% ??? ? ??? ??? ? ??? ???? ??? ????? ????. ?? ?? ??????? ????? ??? ??? ???.85% ????? ?? ???? ?? ????? ?? ???. ?? ?? ????1? ??? ???? ? ??????????? ???0??.','',
           '[??/??? ??](receipt.json),[??/???? ??](exact_optimization_validation.json),[??? ??](per_run_oracles.csv),[?? witness](selected_oracle_witness.json),[??? ??](optimization_trace.json).']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['source_hashes','witness_prediction_hashes','excluded_runs']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-name',required=True);p.add_argument('--max-wave',type=int,default=50);a=p.parse_args();main(a.output_name,a.max_wave)
