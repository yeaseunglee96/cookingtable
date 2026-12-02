"""Post-hoc relaxed F1 ceiling with each video's saved prediction count frozen."""
import argparse
import math
from pathlib import Path
import json
from search import HERE,sha,dump,table
from compare_runs import read_run


def main(run,family=None):
    folder=HERE/'runs'/run;target=folder/('frozen_count_'+family if family else 'frozen_count')
    assert not target.with_suffix('.json').exists() and not target.with_suffix('.csv').exists()
    protocol,items,rows,predictions=read_run(folder,family)
    out=[]
    for row in rows:
        if row['objective']!='boundary_f1':continue
        item=items[row['video_id']];pred=predictions[row['config_id'],row['video_id']];g=len(item['boundaries']);p=len(pred);tp=int(float(row['tp']))
        assert p==int(float(row['n_pred'])) and g==int(float(row['n_ref'])) and 0<=tp<=min(p,g)
        out.append(dict(video_id=row['video_id'],source_group=item['source_group'],human_boundaries=g,predictions=p,actual_tp=tp,relaxed_tp_ceiling=min(p,g),unavoidable_count_misses=max(g-p,0),unavoidable_count_extras=max(p-g,0),relaxed_f1_ceiling=2*min(p,g)/(p+g) if p+g else 1.,actual_f1=float(row['f1']),human_boundaries_per_min=g/(item['duration_s']/60)))
    assert len(out)==32 and len({r['video_id'] for r in out})==32
    g=sum(r['human_boundaries'] for r in out);p=sum(r['predictions'] for r in out);tp=sum(r['actual_tp'] for r in out);maximum=sum(r['relaxed_tp_ceiling'] for r in out)
    assert maximum<=min(p,g) and g==419
    required=math.ceil(.85*(p+g)/2-1e-12)
    table(target.with_suffix('.csv'),out)
    dump(target.with_suffix('.json'),dict(status='passed',family=family,human_boundaries=g,predictions=p,actual_tp=tp,actual_micro_f1=2*tp/(p+g),relaxed_tp_ceiling=maximum,relaxed_micro_f1_ceiling=2*maximum/(p+g),relaxed_macro_f1_ceiling=sum(r['relaxed_f1_ceiling'] for r in out)/32,tp_needed_for85pct_at_frozen_counts=required,remaining_tp_needed=required-tp,count_ceiling_permits85pct=maximum>=required,
        unavoidable_count_misses=sum(r['unavoidable_count_misses'] for r in out),unavoidable_count_extras=sum(r['unavoidable_count_extras'] for r in out),
        source_hashes={name:sha(folder/name) for name in ['protocol.json','crossfit_per_video_scores.csv','predictions.jsonl.gz']},table_sha256=sha(target.with_suffix('.csv')),generator_sha256=sha(Path(__file__)),
        scope='Post-hoc use of query GT counts only for diagnosis. Freely relocate each saved prediction within its own video,ignoring spacing/candidate restrictions;this is a relaxed upper bound,not achievable detector performance or a universal bound. No query GT is supplied to a detector.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(predictions=p,actual_f1=2*tp/(p+g),relaxed_count_ceiling=2*maximum/(p+g),required_tp=required,maximum_tp=maximum)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');parser.add_argument('--family');args=parser.parse_args();main(args.run,args.family)
