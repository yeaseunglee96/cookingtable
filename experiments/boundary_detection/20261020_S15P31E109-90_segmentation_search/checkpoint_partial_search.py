"""Read-only durable snapshot of flushed videos in a live numerical search.

Accept a truncated gzip stream only to recover newline-complete JSON records;
validate full configuration coverage for every declared completed video. Never
select settings or publish partial-cohort performance as the full benchmark.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import zlib
import numpy as np
from search import HERE,ROOT,sha,dump


def complete_json_records(raw):
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS)
    data=decoder.decompress(raw)
    newline=data.rfind(b'\n')
    if newline<0:return [],decoder.eof
    return [json.loads(line) for line in data[:newline+1].splitlines()],decoder.eof


def main(source_name):
    source=HERE/'runs'/source_name
    state_bytes=(source/'run_state.json').read_bytes();state=json.loads(state_bytes)
    assert state['status']=='in_progress_no_crossfit_selection_yet','Use completed-run validation after the worker finishes'
    completed=state['completed_videos'];assert completed
    out=HERE/'partial_snapshots'/(source_name+f'_completed_{len(completed):02d}')
    out.mkdir(parents=True,exist_ok=False)
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    items={i['id']:i for i in protocol['inputs']};expected={(v,c) for v in completed for c in configs}
    assert state['conditions']==len(expected)
    raw=(source/'predictions.jsonl.gz').read_bytes()
    decoded,eof=complete_json_records(raw);kept=[r for r in decoded if r['video_id'] in completed]
    keys=[(r['video_id'],r['config_id']) for r in kept]
    assert len(keys)==len(set(keys)) and set(keys)==expected,'Flushed prefix must contain every configuration exactly once'
    assert all(sha(ROOT/items[v]['label'])==items[v]['label_sha256'] for v in completed)
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for r in kept:
            times=np.asarray(r['times_s'],float);duration=items[r['video_id']]['duration_s']
            assert np.isfinite(times).all() and np.all(times>0) and np.all(times<duration)
            assert np.array_equal(times,np.unique(times))
            stream.write(json.dumps(r,separators=(',',':'))+'\n')
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        reread=[json.loads(line) for line in stream]
    assert reread==kept
    receipt=dict(status='partial_prediction_snapshot_verified_not_a_complete_benchmark',created_utc=datetime.now(timezone.utc).isoformat(),
                 source_run=source_name,completed_videos=completed,total_videos=len(items),configurations=len(configs),prediction_records=len(kept),
                 source_state=state,source_state_snapshot_sha256=hashlib.sha256(state_bytes).hexdigest(),source_protocol_sha256=sha(source/'protocol.json'),
                 source_configurations_sha256=sha(source/'configurations.json'),source_compressed_bytes_read=len(raw),source_compressed_bytes_snapshot_sha256=hashlib.sha256(raw).hexdigest(),
                 source_gzip_stream_at_eof=eof,snapshot_sha256=sha(out/'predictions.jsonl.gz'),
                 counts_by_video=dict(Counter(r['video_id'] for r in kept)),labels_unchanged=True,model_calls=0,paid_calls=0,
                 code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),code_sha256=sha(Path(__file__)),
                 limitations=['Original live file is read only, never repaired, truncated, moved or replaced.',
                              'Source stream may lack gzip footer while the worker is live; the independent snapshot is a complete gzip stream and was reread.',
                              'No configuration selected, no partial F1/IoU summary, no full-dataset completion claim. Final worker must still finish and be independently verified.'])
    dump(out/'receipt.json',receipt)
    print(json.dumps(dict(status=receipt['status'],source_run=source_name,videos=len(completed),records=len(kept),source_eof=eof)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source_run');main(p.parse_args().source_run)
