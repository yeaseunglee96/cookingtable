"""Independent interval IoU formulas and blossom matching, not SciPy assignment."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import networkx as nx


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(out):
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'));items={i['id']:i for i in protocol['inputs']}
    with (out/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    policy_mode='policy' in rows[0];key=lambda r:(r['policy'] if policy_mode else r['config_id'],r['video_id'])
    wanted={key(r) for r in rows};pred={}
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line)
            if key(r) in wanted:pred[key(r)]=r['times_s']
    checked=[]
    for row in rows:
        item=items[row['video_id']];times=sorted(set(pred[key(row)]));assert all(0<t<item['duration_s'] for t in times)
        edges=[0]+times+[item['duration_s']];truth=item['segments'];graph=nx.Graph()
        for i,s in enumerate(truth):
            for j,(start,end) in enumerate(zip(edges[:-1],edges[1:])):
                overlap=max(0,min(s['end_s'],end)-max(s['start_s'],start))
                union=max(0,s['end_s']-s['start_s'])+end-start-overlap
                value=overlap/union if union>0 else 0
                if value>0:graph.add_edge(('truth',i),('prediction',j),weight=value)
        matched=nx.max_weight_matching(graph,maxcardinality=False,weight='weight');total=sum(graph[u][v]['weight'] for u,v in matched)
        expected={'iou_sum':total,'gt_matched_miou':total/len(truth),'symmetric_matched_iou':total/max(len(truth),len(edges)-1),'predicted_matched_miou':total/(len(edges)-1)}
        for field,value in expected.items():
            if field in row:assert math.isclose(value,float(row[field]),rel_tol=1e-10,abs_tol=1e-10),(row['video_id'],field,value,row[field])
        assert int(float(row['n_gt_segments']))==len(truth) and int(float(row['n_pred_segments']))==len(edges)-1
        checked.append(dict(video_id=row['video_id'],objective=row.get('objective',row.get('policy')),matched_pairs=len(matched),iou_sum=total))
    result=dict(status='passed',rows_checked=len(rows),algorithm='NetworkX Edmonds blossom maximum-weight graph matching; separate scalar interval overlap/union implementation',
                networkx=nx.__version__,source_sha256=digest(Path(__file__)),prediction_sha256=digest(out/'predictions.jsonl.gz'),score_sha256=digest(out/'crossfit_per_video_scores.csv'),checks=checked,model_calls=0,paid_calls=0)
    target=out/'independent_interval_validation.json';assert not target.exists(),'Preserve existing verification receipt'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(dict(run=out.name,status='passed',rows_checked=len(rows),networkx=nx.__version__)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_paths',nargs='+',type=Path);a=p.parse_args()
    for path in a.run_paths:verify(path)
