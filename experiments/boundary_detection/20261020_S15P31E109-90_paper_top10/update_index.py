"""Update this experiment's own index row only, after acquiring its axMap claim."""
import argparse
import csv
import io
import json
from prepare import HERE,ROOT,sha,dump


def main(run_id):
    out=HERE/'runs'/run_id
    status=json.loads((out/'run_status.json').read_text(encoding='utf-8'))
    assert status['status']=='completed' and status['viewer_validation']=='passed'
    index=ROOT/'experiments/index.csv'
    before=index.read_bytes()
    raw_lines=before.splitlines(keepends=True)
    ident=HERE.name
    matches=[line for line in raw_lines if line.startswith((ident+',').encode())]
    assert len(matches)==1
    old=matches[0]
    reader=csv.DictReader([raw_lines[0].decode('utf-8-sig'),old.decode('utf-8')])
    row=next(reader);fields=reader.fieldnames
    row['status']='completed'
    row['report_path']=(out/'report.md').relative_to(ROOT).as_posix()
    row['notes']='S15P31E109-90; 32 videos; 451 segments; 419 boundaries; 10 settings; 5120 independently matched conditions; 384 independent optimizer checks; 5 saved baseline replays; 13 reused and 19 new DINO caches; no paid or generative API calls; development-exposed; paper adaptations not Kojh reproduction; local uncommitted run'
    buffer=io.StringIO(newline='')
    writer=csv.DictWriter(buffer,fieldnames=fields,lineterminator='\n')
    writer.writerow(row)
    updated=before.replace(old,buffer.getvalue().encode('utf-8'),1)
    assert updated.replace(buffer.getvalue().encode('utf-8'),b'',1)==before.replace(old,b'',1)
    temporary=HERE/'index_update.pending'
    temporary.write_bytes(updated)
    temporary.replace(index)
    dump(out/'index_update_receipt.json',dict(status='passed',row_id=ident,index_sha256_after=sha(index),other_rows_preserved_byte_for_byte=True))
    print(json.dumps(dict(status='completed',index_row=ident)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);main(p.parse_args().run_id)
