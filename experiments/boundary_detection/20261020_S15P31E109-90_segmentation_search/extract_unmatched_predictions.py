"""Predeclared extra-cut samples; benchmark mismatch is not semantic judgment."""
import argparse
import csv
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump,match
from analyze_run import make_strip


def main(run_name):
    source=HERE/'runs'/run_name
    assert json.loads((source/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    items={i['id']:i for i in protocol['inputs']};assert len(items)==32
    out=source/'false_positive_review';out.mkdir(exist_ok=False)
    with (source/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    wanted={(r['config_id'],r['video_id']) for r in rows};pred={}
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:pred[key]=r['times_s']
    assert set(pred)==wanted
    def density(row):
        item=items[row['video_id']];rate=60*len(item['boundaries'])/item['duration_s']
        return 'sparse' if rate<2 else 'middle' if rate<4 else 'dense'
    chosen=[]
    for bucket in ['sparse','middle','dense']:
        subset=[r for r in rows if r['objective']=='boundary_f1' and density(r)==bucket and float(r['fp'])>0]
        if subset:chosen.append((bucket,max(subset,key=lambda r:(float(r['fp']),r['video_id']))))
    subset=[r for r in rows if r['objective']=='interval_iou' and float(r['fp'])>0]
    if subset:chosen.append(('interval_most_extra',max(subset,key=lambda r:(float(r['fp']),r['video_id']))))
    cases=[]
    for selection,row in chosen:
        item=items[row['video_id']];times=pred[row['config_id'],row['video_id']]
        refs=np.array([b['time_s'] for b in item['boundaries']])
        pairs,_=match(times,refs,1);matched={c for r,c in pairs}
        extras=[j for j in range(len(times)) if j not in matched]
        assert len(extras)==int(float(row['fp']))
        index=extras[len(extras)//2];timestamp=times[index]
        active=[s for s in item['segments'] if s['start_s']<=timestamp<s['end_s']]
        label=' / '.join(s['label'] for s in active) or 'outside reference segments'
        nearest=int(np.argmin(abs(refs-timestamp))) if len(refs) else None
        assert sha(ROOT/item['video'])==item['video_sha256']
        assert sha(ROOT/item['label'])==item['label_sha256']
        image=selection+'_'+item['id']+'.jpg'
        targets=make_strip(ROOT/item['video'],timestamp,out/image,label,heading='PRED',duration=item['duration_s'])
        cases.append(dict(selection=selection,objective=row['objective'],video_id=item['id'],config_id=row['config_id'],
            event='unmatched_prediction',prediction_time_s=timestamp,active_reference_segments=active,
            nearest_reference=item['boundaries'][nearest] if nearest is not None else None,
            nearest_reference_distance_s=float(abs(refs[nearest]-timestamp)) if nearest is not None else None,
            matching_reason='within_tolerance_but_one_to_one_competition' if nearest is not None and abs(refs[nearest]-timestamp)<=1+1e-9 else 'no_reference_within_one_second',
            video_fp=int(float(row['fp'])),video_fn=int(float(row['fn'])),video_f1=float(row['f1']),
            image=image,image_sha256=sha(out/image),source_video_sha256=item['video_sha256'],nominal_frame_targets_s=targets,
            status='sampled_agent_review_pending_not_human_reviewed'))
    dump(out/'cases.json',cases)
    dump(out/'receipt.json',dict(status='sampled_agent_review_pending',created_utc=datetime.now(timezone.utc).isoformat(),
        source_run=run_name,source_protocol_sha256=sha(source/'protocol.json'),source_predictions_sha256=sha(source/'predictions.jsonl.gz'),
        code_sha256=sha(Path(__file__)),strip_source_sha256=sha(HERE/'analyze_run.py'),code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        selection='Boundary policy: highest FP-count video in each human-density bucket, middle unmatched prediction. Interval policy: highest FP-count video, middle unmatched prediction. Ties by video ID. No visual cherry-picking.',
        cases=len(cases),model_calls=0,paid_calls=0,
        scope='Original-video frame targets,not exact decoded timestamps; OpenCV seeking. Benchmark false-positive status is not proof that the cut lacks semantic detail. No GT edits or new human review.'))
    print(json.dumps(dict(run=run_name,cases=len(cases))))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_name');main(p.parse_args().run_name)
