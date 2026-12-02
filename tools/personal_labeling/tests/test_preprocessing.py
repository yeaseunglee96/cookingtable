"""Disposable PostgreSQL integration: unknown usage, dedup, and immutable receipts."""
import json
from pathlib import Path
import sys
import tempfile
import time
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'labeling_desktop'))
from audit import Journal
from preprocessing import ingest
from collect import sql

database='robotable_preprocessing_test_'+str(time.time_ns())
created=False
try:
    sql(f'CREATE DATABASE "{database}" OWNER robotable;','postgres');created=True
    with tempfile.TemporaryDirectory() as d:
        j=Journal(d,'d'*64);run=str(uuid.uuid4());call=str(uuid.uuid4())
        j.write('run_started',dict(stage='preprocessing'),run)
        fields=dict(call_id=call,second=5,model='gemini-3.8-flash',thinking_level='medium',prompt_sha256='a'*64,jpeg_sha256='b'*64)
        j.write('call_started',fields,run)
        raw={'candidates':[{'content':{'parts':[{'text':'test scene description'}]}}]}
        j.write('response_received',dict(call_id=call,second=5,http_status=200,raw_response=raw,raw_response_body=json.dumps(raw)),run)
        j.write('call_finished',dict(call_id=call,second=5,outcome='invalid',elapsed_ms=10,
            raw_usage=dict(promptTokenCount=10,candidatesTokenCount=3,thoughtsTokenCount=2,totalTokenCount=15)),run)
        j.write('cache_reused',dict(second=0),run)
        j.write('call_started',{**fields,'call_id':str(uuid.uuid4()),'second':6},run)
        assert ingest([j.path],database)['inserted']==6
        assert ingest([j.path],database)['inserted']==0
        assert sql('SELECT attempted_calls,unknown_usage_calls,measured_total_tokens,complete_total_tokens IS NULL,reused_seconds FROM preprocessing_audit.run_summary;',database)=='2|1|15|t|1'
        assert json.loads(sql('SELECT raw_response_body FROM preprocessing_audit.response;',database))==raw
        # Usage remains measurable when response was saved but completion was lost.
        second_call=str(uuid.uuid4());j.write('call_started',{**fields,'call_id':second_call,'second':7},run)
        j.write('response_received',dict(call_id=second_call,second=7,http_status=200,
            raw_response={},raw_response_body='{}',raw_usage=dict(totalTokenCount=9)),run)
        assert ingest([j.path],database)['inserted']==2
        assert sql("SELECT total_tokens FROM preprocessing_audit.api_call WHERE video_second=7;",database)=='9'
        fractional=str(uuid.uuid4())
        j.write('call_started',dict(fields,call_id=fractional,second=0,time_s=.25,sample_index=1,sampling_fps=4),run)
        j.write('call_finished',dict(call_id=fractional,second=0,time_s=.25,sample_index=1,sampling_fps=4,outcome='valid',raw_usage=dict(totalTokenCount=4)),run)
        terminal_run=str(uuid.uuid4())
        terminal_payload=dict(batch_id=terminal_run,response_sha256='f'*64,response_file='responses.jsonl',
            raw_responses=[dict(sample_index=1,sampling_fps=4,model='external-terminal',thinking_level=None,label='Cooking',description='Visible contents.')])
        j.write('terminal_request_exported',dict(batch_id=terminal_run,sampling_fps=4,model='external-terminal'),terminal_run)
        j.write('terminal_response_imported',terminal_payload,terminal_run)
        j.write('terminal_response_imported',terminal_payload,terminal_run)
        assert ingest([j.path],database)['inserted']==5
        assert sql(f"SELECT sample_time_s,sample_index,sampling_fps FROM preprocessing_audit.api_call WHERE call_id='{fractional}';",database)=='0.25|1|4'
        assert sql('SELECT count(*),min(usage_status) FROM preprocessing_audit.terminal_response;',database)=='1|unavailable'
        assert sql('SELECT sample_time_s FROM preprocessing_audit.terminal_response;',database)=='0.25'
        assert sql('SELECT count(*) FROM preprocessing_audit.api_call;',database)=='4'
        try:sql('UPDATE preprocessing_audit.event SET payload=payload;',database)
        except RuntimeError:pass
        else:raise AssertionError('Audit history editable')
        rows=[json.loads(x) for x in j.path.read_text(encoding='utf8').splitlines()]
        rows[0]['payload']['stage']='conflicting';bad=Path(d)/'bad.jsonl';bad.write_text('\n'.join(json.dumps(e) for e in rows),encoding='utf8')
        try:ingest([bad],database)
        except RuntimeError:pass
        else:raise AssertionError('Conflicting receipt accepted')
    print('PASS: actual attempts, provider totals, unknown usage, cache reuse, duplicate ingest, conflicting receipt rejection, append-only audit')
finally:
    if created:sql(f'DROP DATABASE "{database}";','postgres')
