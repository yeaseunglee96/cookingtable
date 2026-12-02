"""Check selected policies against independently computed utility optima."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import numpy as np
from search import HERE,sha,dump


def optimum(times,utilities,spacing,limit):
    # Longest weighted path over compatible earlier candidates,with an explicit
    # last-selected node and count. Does not call production interval DP.
    times=np.asarray(times);utilities=np.asarray(utilities);keep=utilities>0
    times=times[keep];utilities=utilities[keep];n=len(times)
    if not n:return 0.
    limit=n if limit is None else min(n,limit)
    if not limit:return 0.
    compatible=[[j for j in range(i) if times[i]-times[j]>=spacing-1e-9] for i in range(n)]
    last=utilities.copy();best=float(last.max())
    for count in range(2,limit+1):
        current=np.full(n,-np.inf)
        for i,earlier in enumerate(compatible):
            if earlier:current[i]=utilities[i]+max(last[j] for j in earlier)
        best=max(best,float(current.max()));last=current
        if not np.isfinite(last).any():break
    return best


def main(run):
    folder=HERE/'runs'/run;target=folder/'calibrated_selection_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());items={i['id']:i for i in protocol['inputs']}
    configs=json.loads((folder/'configurations.json').read_text())['configs']
    rows=[]
    for name in ['crossfit_per_video_scores.csv','family_conditions/crossfit_per_video_scores.csv']:
        with (folder/name).open(encoding='utf-8-sig',newline='') as stream:rows+=list(csv.DictReader(stream))
    wanted={(r['config_id'],r['video_id']) for r in rows if configs[r['config_id']]['family']!='inherited'}
    predictions={}
    with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:assert key not in predictions;predictions[key]=r['times_s']
    assert set(predictions)==wanted
    curves={}
    with gzip.open(folder/'calibration_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line)
            if r['outer_fold']==protocol['fold_by_video'][r['video_id']]:curves[r['video_id'],r['family'],r['profile_window_s'],r['negative_mode']]=r
    gaps=[]
    for ident,vid in sorted(wanted):
        s=configs[ident];r=curves[vid,s['family'],s['profile_window_s'],s['negative_mode']]
        times=np.asarray(r['anchors']);scores=np.asarray(r['transforms'][s['calibration']]);raw=np.asarray(r['raw'])
        score=np.where(raw>=s['raw_score_gate'],scores,0.);utility=score-s['score_floor']
        idx=[r['anchors'].index(t) for t in predictions[ident,vid]]
        assert all(utility[j]>0 and raw[j]>=s['raw_score_gate'] for j in idx)
        cap=None if s['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*s['cap_per_min'])
        assert cap is None or len(idx)<=cap
        assert all(b-a>=s['spacing_s']-1e-9 for a,b in zip(predictions[ident,vid],predictions[ident,vid][1:]))
        expected=optimum(times,utility,s['spacing_s'],cap);actual=float(utility[idx].sum())
        gap=abs(expected-actual);assert gap<=1e-9,(vid,ident,expected,actual);gaps.append(gap)
    dump(target,dict(status='passed',selected_rows=len(rows),unique_calibrated_selections_checked=len(wanted),maximum_utility_gap=max(gaps,default=0.),algorithm='Independent explicit-last-node/count weighted DAG path optimum;ties need not choose identical arrays.',verifier_sha256=sha(Path(__file__)),curves_sha256=sha(folder/'calibration_curves.jsonl.gz'),predictions_sha256=sha(folder/'predictions.jsonl.gz'),scope='Selected policy raw gate,floor,spacing,cap and optimal utility;not independent feature distances or semantic validation.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',unique_selections=len(wanted),maximum_gap=max(gaps,default=0.))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
