"""After worker completion, prove the live prefix snapshot equals final output."""
import argparse
import gzip
import json
from pathlib import Path
from search import HERE,sha,dump


def verify(snapshot):
    receipt=json.loads((snapshot/'receipt.json').read_text(encoding='utf-8'))
    source=HERE/'runs'/receipt['source_run'];validation=json.loads((source/'validation.json').read_text(encoding='utf-8'))
    assert validation['status']=='passed' and validation['videos']==receipt['total_videos']
    assert sha(snapshot/'predictions.jsonl.gz')==receipt['snapshot_sha256']
    assert sha(source/'configurations.json')==receipt['source_configurations_sha256']
    with gzip.open(snapshot/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        prior=[json.loads(line) for line in stream]
    expected={(r['video_id'],r['config_id']):r['times_s'] for r in prior}
    assert len(expected)==len(prior)==receipt['prediction_records']
    found={}
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);key=(row['video_id'],row['config_id'])
            if row['video_id'] in receipt['completed_videos']:
                assert key not in found;found[key]=row['times_s']
    assert found==expected,'Final predictions must exactly match the earlier flushed-video snapshot'
    target=snapshot/'comparison_with_final.json';assert not target.exists(),'Preserve existing receipt'
    dump(target,dict(status='passed',prediction_records=len(found),source_run=source.name,snapshot_sha256=sha(snapshot/'predictions.jsonl.gz'),
         final_prediction_sha256=sha(source/'predictions.jsonl.gz'),final_validation_sha256=sha(source/'validation.json'),
         code_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',source_run=source.name,records=len(found))))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);verify(p.parse_args().snapshot)
