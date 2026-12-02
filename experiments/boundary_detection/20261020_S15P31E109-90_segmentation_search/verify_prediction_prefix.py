"""Read-only exact-control audit of an immutable byte prefix of a growing gzip.

Never treats an open prediction file as a completed run. Final full comparison
is still required. A captured prefix can be rechecked against final file bytes.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import zlib
from search import HERE, sha, dump


def decode_prefix(raw):
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS)
    decoded=decoder.decompress(raw)
    assert not decoder.unused_data,'Unexpected concatenated gzip members'
    complete,tail=decoded.rsplit(b'\n',1) if b'\n' in decoded else (b'',decoded)
    rows=[json.loads(line) for line in complete.split(b'\n') if line]
    return rows,dict(gzip_member_complete=decoder.eof,decoded_bytes=len(decoded),discarded_incomplete_line_bytes=len(tail))


def verify(old_name,new_name,diagnostic):
    old=HERE/'runs'/old_name;new=HERE/'runs'/new_name
    out=HERE/'diagnostics'/diagnostic;assert not out.exists()
    a=json.loads((old/'protocol.json').read_text(encoding='utf-8'));b=json.loads((new/'protocol.json').read_text(encoding='utf-8'))
    assert a['inputs']==b['inputs'] and a['fold_by_video']==b['fold_by_video']
    controls=json.loads((old/'configurations.json').read_text(encoding='utf-8'))['configs']
    configs=json.loads((new/'configurations.json').read_text(encoding='utf-8'))['configs']
    assert len(controls)==1728 and all(configs.get(key)==value for key,value in controls.items())
    previous={}
    with gzip.open(old/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);key=row['config_id'],row['video_id'];assert key not in previous
            previous[key]=row['times_s']
    assert len(previous)==55296
    raw=(new/'predictions.jsonl.gz').read_bytes()
    rows,decode=decode_prefix(raw);seen=set();counts=Counter();mismatches=[]
    for row in rows:
        key=row['config_id'],row['video_id'];assert key not in seen;seen.add(key)
        assert key[0] in configs
        if key[0] in controls:
            assert key in previous;counts[key[1]]+=1
            if row['times_s']!=previous[key]:mismatches.append(dict(config_id=key[0],video_id=key[1],old_times_s=previous[key],new_times_s=row['times_s']))
    assert counts,'Wait for at least one complete original-control record'
    result=dict(status='passed_partial_control_prefix' if not mismatches else 'control_mismatches_found',
        created_utc=datetime.now(timezone.utc).isoformat(),old_run=old_name,new_run=new_name,
        source_compressed_bytes_captured=len(raw),compressed_prefix_sha256=hashlib.sha256(raw).hexdigest(),
        complete_json_rows=len(rows),control_rows_compared=sum(counts.values()),control_rows_per_video=dict(counts),
        full_video_control_sets=sum(n==1728 for n in counts.values()),mismatches=mismatches,**decode,
        source_protocol_sha256=sha(new/'protocol.json'),source_configs_sha256=sha(new/'configurations.json'),
        old_prediction_sha256=sha(old/'predictions.jsonl.gz'),verifier_sha256=sha(Path(__file__)),
        scope='Partial prefix exact-control comparison only. Does not establish full-run completion,current process liveness,all32-video control equality,reference exclusions or detector performance. Never stage the growing gzip as a complete result. Require full control comparison after completion.',
        model_calls=0,paid_calls=0)
    out.mkdir();dump(out/'receipt.json',result)
    print(json.dumps({key:value for key,value in result.items() if key!='mismatches'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('new_run');parser.add_argument('--old-run',default='20261020_wave32_proposal_context32');parser.add_argument('--diagnostic',required=True)
    args=parser.parse_args();verify(args.old_run,args.new_run,args.diagnostic)
