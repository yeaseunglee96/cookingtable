"""Post-hoc density interpretation from completed saved ranking data;no rescore."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump,table
from boundary_ranking import ranking_curve


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def main(name):
    out=HERE/'diagnostics'/name;assert not (out/'density_baseline_validation.json').exists()
    validation=json.loads((out/'validation.json').read_text(encoding='utf-8'));assert validation['status']=='passed'
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    source=HERE/'runs'/protocol['source_run'];assert sha(source/'protocol.json')==protocol['source_protocol_sha256']
    source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    truth={item['id']:[b['time_s'] for b in item['boundaries']] for item in source_protocol['inputs']}
    assert all(sha(ROOT/item['label'])==item['label_sha256'] for item in source_protocol['inputs'])
    records=read(out/'candidate_scores.csv');videos=read(out/'per_video.csv');assert len(records)==6807 and len(videos)==32
    result=[]
    for row in videos:
        vid=row['video_id'];equal=[dict(video_id=vid,time_s=float(r['time_s']),score=0.) for r in records if r['video_id']==vid]
        curve,ap=ranking_curve(equal,{vid:truth[vid]});other,ap2=ranking_curve(equal,{vid:truth[vid]},True)
        assert curve==other and ap==ap2
        result.append(dict(video_id=vid,density_bucket=row['density_bucket'],actual_meaning='raw candidate ranking before spacing/caps',
            selected_score_average_precision=float(row['average_precision']),all_equal_score_average_precision=ap,
            candidates=len(equal),n_ref=len(truth[vid])))
    slices=[]
    for bucket in ['sparse','middle','dense']:
        rows=[r for r in result if r['density_bucket']==bucket]
        slices.append(dict(density_bucket=bucket,videos=len(rows),mean_video_AP=float(np.mean([r['selected_score_average_precision'] for r in rows])),
            mean_all_equal_video_AP=float(np.mean([r['all_equal_score_average_precision'] for r in rows]))))
    table(out/'per_video_density_baseline.csv',result);table(out/'density_baseline_comparison.csv',slices)
    dump(out/'density_baseline_validation.json',dict(status='passed',videos=32,source_candidates_sha256=sha(out/'candidate_scores.csv'),source_AP_sha256=sha(out/'per_video.csv'),
        source_GT_protocol_sha256=sha(source/'protocol.json'),procedure_sha256=sha(Path(__file__)),density_slices=slices,
        macro_all_equal_video_AP=float(np.mean([r['all_equal_score_average_precision'] for r in result])),
        independent_matching='SciPy sparse and NetworkX bipartite matching for every video tied-score control',new_encoder_forwards=0,paid_calls=0,
        scope='Post-hoc interpretation of completed fixed ranking data,no score reconstruction or detector tuning. All-equal-score baseline is not a random ranking expectation or class-prevalence adjustment.'))
    print(json.dumps(slices))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('diagnostic');main(parser.parse_args().diagnostic)
