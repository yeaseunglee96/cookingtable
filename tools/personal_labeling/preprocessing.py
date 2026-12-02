"""Admin import of append-only desktop preprocessing receipts; no label JSON required."""
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import uuid
from collect import sql, literal, ensure_database

KINDS={'media_opened','run_started','call_started','response_received','call_finished','cache_reused','run_finished','review_exported',
       'boundary_comparison_saved','terminal_request_exported','terminal_response_imported'}


def validate(event):
    if event.get('tool')!='robotable-preprocessing-audit' or event.get('format_version')!=1:
        raise ValueError('Unsupported preprocessing receipt')
    uuid.UUID(event['event_id']);uuid.UUID(event['run_id'])
    if not re.fullmatch('[a-f0-9]{64}',event['sha256']):raise ValueError('Invalid SHA256')
    timestamp=datetime.fromisoformat(event['occurred_at'])
    if timestamp.tzinfo is None:raise ValueError('Receipt requires timezone')
    if event['event_type'] not in KINDS or type(event['payload']) is not dict:raise ValueError('Invalid receipt type/payload')
    p=event['payload'];kind=event['event_type']
    if 'time_s' in p and (type(p['time_s']) not in (int,float) or not math.isfinite(p['time_s']) or p['time_s']<0):raise ValueError('Invalid frame timestamp')
    if 'sample_index' in p and (type(p['sample_index']) is not int or p['sample_index']<0):raise ValueError('Invalid sample index')
    if 'sampling_fps' in p and (type(p['sampling_fps']) not in (int,float) or not math.isfinite(p['sampling_fps']) or p['sampling_fps']<=0):raise ValueError('Invalid sampling FPS')
    if kind in ('call_started','response_received','call_finished'):uuid.UUID(p['call_id'])
    if kind in ('call_started','response_received','call_finished','cache_reused'):
        if type(p['second']) is not int or p['second']<0:raise ValueError('Invalid video second')
    if kind=='call_started':
        if p['model']!='gemini-3.8-flash' or p['thinking_level']!='medium':raise ValueError('Unexpected model/settings')
        for key in ('prompt_sha256','jpeg_sha256'):
            if not re.fullmatch('[a-f0-9]{64}',p[key]):raise ValueError('Invalid fingerprint')
    if kind in ('response_received','call_finished'):
        if kind=='call_finished' and p['outcome'] not in ('valid','invalid','failed'):raise ValueError('Invalid outcome')
        usage=p.get('raw_usage',{})
        if type(usage) is not dict:raise ValueError('Invalid raw usage')
        for key in ('promptTokenCount','cachedContentTokenCount','candidatesTokenCount','thoughtsTokenCount','totalTokenCount'):
            if key in usage and (type(usage[key]) is not int or usage[key]<0):raise ValueError('Invalid token count')
    return dict(event_id=event['event_id'],run_id=event['run_id'],video_sha256=event['sha256'],
                occurred_at=event['occurred_at'],event_type=kind,payload=p,
                receipt_sha256=hashlib.sha256(json.dumps(event,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest())


def ingest(files,database='robotable_research',dry_run=False):
    rows={}
    for file in files:
        for number,line in enumerate(Path(file).read_text(encoding='utf-8-sig').splitlines(),1):
            if not line.strip():continue
            try:row=validate(json.loads(line))
            except (ValueError,KeyError,TypeError) as error:raise ValueError(f'{file}:{number}: {error}') from None
            if row['event_id'] in rows and rows[row['event_id']]!=row:raise ValueError('Conflicting receipt ID')
            rows[row['event_id']]=row
    if not rows:raise ValueError('No preprocessing receipts')
    if dry_run:return dict(validated_events=len(rows),database_written=False)
    ensure_database(database)
    sql(Path(__file__).with_name('preprocessing-schema.sql').read_text(encoding='utf8'),database)
    payload=literal(json.dumps(list(rows.values()),ensure_ascii=False))
    result=sql(f'''BEGIN;
SELECT pg_advisory_xact_lock(hashtextextended('preprocessing_audit:ingest',0));
CREATE TEMP TABLE incoming ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset({payload}::jsonb)
AS x(event_id uuid,run_id uuid,video_sha256 text,occurred_at timestamptz,event_type text,payload jsonb,receipt_sha256 text);
DO $$ BEGIN IF EXISTS(SELECT 1 FROM incoming i JOIN preprocessing_audit.event e USING(event_id) WHERE i.receipt_sha256<>e.receipt_sha256)
THEN RAISE EXCEPTION 'Conflicting immutable preprocessing receipt'; END IF; END $$;
WITH added AS(INSERT INTO preprocessing_audit.event(event_id,run_id,video_sha256,occurred_at,event_type,payload,receipt_sha256)
SELECT event_id,run_id,video_sha256,occurred_at,event_type,payload,receipt_sha256 FROM incoming ON CONFLICT(event_id) DO NOTHING RETURNING 1)
SELECT count(*) FROM added;
COMMIT;''',database)
    return dict(validated_events=len(rows),inserted=int(result.splitlines()[-1]))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files',type=Path,nargs='+');parser.add_argument('--database',default='robotable_research');parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args();print(json.dumps(ingest(args.files,args.database,args.dry_run),ensure_ascii=False))
