"""Independent graph matching and timestamp/metric checks; no decoder/model calls."""
import hashlib
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent


def maximum_matching(predictions,references,tolerance):
    owner={}
    def augment(i,seen):
        for j,r in enumerate(references):
            if j in seen or abs(predictions[i]-r)>tolerance:continue
            seen.add(j)
            if j not in owner or augment(owner[j],seen):owner[j]=i;return True
        return False
    return sum(augment(i,set()) for i in range(len(predictions)))


def main():
    root=HERE/'runs/hsv3-fixed-v1';read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
    protocol,result=read(root/'protocol.json'),read(root/'result.json')
    assert hashlib.sha256((root/'protocol.json').read_bytes()).hexdigest()==result['protocol_sha256']
    totals={k:{str(t):[0,0,0] for t in [1,3,5]} for k in ['baseline','mobile','hsv_topK']};checks=0;sample_count=0;refs=0
    for source in protocol['profiles']:
        row=read(root/(source['video_id']+'.json'));frames=row['timestamps_and_frame_hashes'];n=row['sample_count']
        assert [f['sample_index'] for f in frames]==list(range(n)) and [f['target_time_s'] for f in frames]==list(range(n))
        assert n==math.ceil(row['duration_s']-1e-9) and row['rgb_bytes']==n*64*64*3
        assert len(row['scores'])==n and all(math.isfinite(s) and 0<=s<=2+1e-9 for s in row['scores'])
        assert all(type(f['original_pts']) is int and f['normalized_pts_time_s']+1e-9>=f['target_time_s'] for f in frames)
        assert all(a['source_frame_index']<b['source_frame_index'] and a['original_pts_time_s']<b['original_pts_time_s'] for a,b in zip(frames,frames[1:]))
        assert all(abs(f['normalized_pts_time_s']-(f['original_pts_time_s']-frames[0]['original_pts_time_s']))<1e-6 for f in frames)
        hp=row['methods']['hsv_topK']['predictions_s'];assert len(hp)<=row['budget']==len(row['methods']['mobile']['predictions_s'])
        assert hp==sorted(set(hp)) and all(b-a>=2 for a,b in zip(hp,hp[1:]))
        for i in map(int,hp):assert 0<i<n-1 and row['scores'][i]>row['scores'][i-1] and row['scores'][i]>=row['scores'][i+1]
        for method,values in row['methods'].items():
            for tol in [1,3,5]:
                tp=maximum_matching(values['predictions_s'],row['references_s'],tol);fp=len(values['predictions_s'])-tp;fn=len(row['references_s'])-tp
                actual=values['metrics'][str(tol)];assert (tp,fp,fn)==tuple(actual[k] for k in ['tp','fp','fn'])
                for i,v in enumerate([tp,fp,fn]):totals[method][str(tol)][i]+=v
                checks+=1
        sample_count+=n;refs+=len(row['references_s'])
    for method,group in totals.items():
        for tol,counts in group.items():assert counts==[result['micro'][method][tol][k] for k in ['tp','fp','fn']]
    value={'status':'PASS','independent_graph_matches':checks,'sources':3,'samples':sample_count,'references':refs,
           'strict_source_pts_and_target_separation':True,'local_peak_nms_and_budget_checks':True,'micro_reaggregation':True,
           'not_verified':'No new pixels decoded; raw RGB/hash values remain the measured generator receipt, not independently regenerated here.',
           'result_sha256':hashlib.sha256((root/'result.json').read_bytes()).hexdigest(),
           'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'model_calls':0}
    with (root/'verification.json').open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
    print(json.dumps(value))


if __name__=='__main__':main()
