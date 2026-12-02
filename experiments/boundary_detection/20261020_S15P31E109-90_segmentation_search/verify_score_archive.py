"""Replay both W35 main and restricted saved policies from the W36 raw archive."""
import argparse
import gzip
import json
import math
from pathlib import Path
import numpy as np
from search import HERE,sha,dump
from query_score_archive import QueryScoreArchive
from relative_context import select_positive_candidates


def main(source_run):
    archive=QueryScoreArchive(source_run);target=archive.folder/'score_archive_replay_validation.json';assert not target.exists()
    item={i['id']:i for i in archive.protocol['inputs']};checks=[]
    semantic={(r['fold'],r['objective']):r['configuration'] for r in json.loads((archive.folder/'base_configurations_by_fold.json').read_text())}
    for run in ['20261020_wave35_activity_fusion32','20261020_wave35_activity_fusion32/h']:
        folder=HERE/'runs'/run;protocol=json.loads((folder/'protocol.json').read_text());assert protocol['inputs']==archive.protocol['inputs']
        assert protocol['inherited_semantic']==archive.protocol['inherited_semantic'] and protocol['activity_features']==archive.protocol['activity_features']
        selected=json.loads((folder/'selected_by_fold.json').read_text());lookup={(r['fold'],r['objective']):r for r in selected}
        wanted={(lookup[protocol['fold_by_video'][vid],o]['config_id'],vid) for vid in item for o in ['boundary_f1','interval_iou']};expected={}
        with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['config_id'],r['video_id']
                if key in wanted:expected[key]=r['times_s']
        assert set(expected)==wanted
        for vid in item:
            fold=protocol['fold_by_video'][vid]
            for objective in ['boundary_f1','interval_iou']:
                row=lookup[fold,objective];spec=row['configuration'];score=archive.score(fold,vid,spec)
                resolved=semantic[fold,spec['base_policy']] if spec['family']=='inherited' else spec
                cap=None if resolved['cap_per_min'] is None else math.ceil(item[vid]['duration_s']/60*resolved['cap_per_min'])
                times=select_positive_candidates(archive.anchors[fold,vid],score,resolved['spacing_s'],resolved['score_floor'],cap)
                np.testing.assert_array_equal(times,expected[row['config_id'],vid])
                checks.append(dict(run=run,video_id=vid,objective=objective,config_id=row['config_id'],timestamps_exact=True))
    assert len(checks)==128
    dump(target,dict(status='passed',selected_arrays_exact=128,archive=archive.receipt,checks=checks,verifier_sha256=sha(Path(__file__)),archive_loader_sha256=sha(HERE/'query_score_archive.py'),scope='Exact W35 main/h selected-array replay;not all W35 grid arrays,independent score inference or final testing.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',selected_arrays_exact=128,maximum_recovery_disagreement=archive.maximum_base_recovery_disagreement)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source_run');main(parser.parse_args().source_run)
