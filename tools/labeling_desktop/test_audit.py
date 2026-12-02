"""No paid requests: simulate provider receipts, malformed output, and cache reuse."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import urllib.request
import urllib.error
import io
from ai import classify, make_prompt
from audit import Journal
from app import Analysis
from core import PROMPT_VERSION
from PySide6.QtCore import QCoreApplication

app=QCoreApplication([])
class Response:
    def __init__(self,label):self.label=label
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self):return json.dumps(dict(candidates=[dict(content=dict(parts=[dict(text=self.label)]))],
        usageMetadata=dict(promptTokenCount=10,candidatesTokenCount=3,thoughtsTokenCount=2,totalTokenCount=15),modelVersion='test-provider-version')).encode()

with patch.object(urllib.request,'urlopen',return_value=Response('invalid JSON')):
    receipt={}
    try:classify(b'jpeg',0,None,'not-a-key',receipt.update)
    except RuntimeError:pass
    else:raise AssertionError('Malformed response accepted')
    assert receipt['raw_usage']['totalTokenCount']==15
    assert receipt['raw_response']['candidates'][0]['content']['parts'][0]['text']=='invalid JSON'
    assert json.loads(receipt['raw_response_body'])==receipt['raw_response']

# Open labels and complete descriptions are accepted; legacy flags are optional.
description='A detailed observation of the visible contents and cooking action. ' * 200
with patch.object(urllib.request,'urlopen',return_value=Response(json.dumps(dict(label='Sprinkling solids',description=description)))) as provider:
    receipt={};result=classify(b'jpeg',0,None,'not-a-key',receipt.update)
    assert result['label']=='Sprinkling solids' and result['description']==description.strip()
    assert 'uncertain' not in result and 'reason' not in result
    assert json.loads(receipt['raw_response']['candidates'][0]['content']['parts'][0]['text'])['description']==description
    prompt=json.loads(provider.call_args.args[0].data)['contents'][0]['parts'][0]['text']
    assert 'Write BOTH values entirely in English' in prompt and prompt==make_prompt(0,None)
for invalid in (dict(label='볶기',reason='old short reason',uncertain=False),dict(label='볶기',description=''),dict(label=3,description='visible')):
    with patch.object(urllib.request,'urlopen',return_value=Response(json.dumps(invalid))):
        receipt={}
        try:classify(b'jpeg',0,None,'not-a-key',receipt.update)
        except RuntimeError:pass
        else:raise AssertionError('Missing/invalid free description accepted')
        assert 'raw_response_body' in receipt

class BadEnvelope(Response):
    def read(self):return b'not a JSON envelope'
with patch.object(urllib.request,'urlopen',return_value=BadEnvelope('')):
    receipt={}
    try:classify(b'jpeg',0,None,'not-a-key',receipt.update)
    except RuntimeError:pass
    else:raise AssertionError('Malformed envelope accepted')
    assert receipt['raw_response_body']=='not a JSON envelope'

body=b'{"error":{"code":429,"message":"quota"}}'
error=urllib.error.HTTPError('https://example.invalid',429,'quota',{},io.BytesIO(body))
with patch.object(urllib.request,'urlopen',side_effect=error):
    receipt={}
    try:classify(b'jpeg',0,None,'not-a-key',receipt.update)
    except RuntimeError:pass
    else:raise AssertionError('HTTP failure accepted')
    assert receipt['http_status']==429 and receipt['raw_response_body'].encode()==body

with tempfile.TemporaryDirectory() as d:
    sha='e'*64;journal=Journal(d,sha)
    analysis=Analysis('unused',2,{'0':dict(label='cached'),'1':dict(label='cached')},'not-a-key',journal)
    with patch('app.classify',side_effect=AssertionError('Cache called provider')):
        analysis.run()
    events=[json.loads(x) for x in journal.path.read_text(encoding='utf8').splitlines()]
    assert sum(e['event_type']=='cache_reused' for e in events)==2
    assert not any(e['event_type']=='call_started' for e in events)
    assert events[-1]['payload']['attempted_calls']==0
    journal.export(Path(d)/'export.jsonl');assert (Path(d)/'export.jsonl').read_bytes()==journal.path.read_bytes()
    video=next(Path('video').glob('*f52dc07b0853/*.mp4'),None)
    if video:
        for valid in (True,False):
            j=Journal(Path(d)/str(valid),sha)
            response=Response(json.dumps(dict(label='Adding solids',description='A bowl releases pieces into the pan.')) if valid else 'invalid JSON')
            analysis=Analysis(video,1,{},'not-a-key',j)
            with patch.object(urllib.request,'urlopen',return_value=response):analysis.run()
            events=[json.loads(x) for x in j.path.read_text(encoding='utf8').splitlines()]
            calls=[e for e in events if e['event_type']=='call_finished']
            assert len(calls)==1 and calls[0]['payload']['raw_usage']['totalTokenCount']==15
            assert calls[0]['payload']['outcome']==('valid' if valid else 'invalid')
            original=[e for e in events if e['event_type']=='response_received']
            assert len(original)==1 and original[0]['payload']['raw_response_body'].encode()==response.read()
            assert events.index(original[0])<events.index(calls[0])
            assert calls[0]['payload']['response_event_id']==original[0]['event_id']
            if valid:
                assert calls[0]['payload']['description']=='A bowl releases pieces into the pan.'
                assert analysis.samples['0']['prompt_version']==PROMPT_VERSION
                assert analysis.samples['0']['output_language']=='en'
                assert analysis.samples['0']['response_event_id']==original[0]['event_id']
                assert analysis.samples['0']['run_id']==calls[0]['run_id']
            assert events[-1]['payload']['completed']==valid
print('PASS: open labels and full descriptions; invalid/HTTP raw receipts; versioned response links; cached frames issue zero calls; ledger export')

# At native FPS, resume by sample index, including fractional-second positions.
import cv2
import numpy as np
with tempfile.TemporaryDirectory() as d:
    root=Path(d);video=root/'four_fps.mp4'
    encoder=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'mp4v'),4,(64,48))
    for i in range(8):encoder.write(np.full((48,64,3),i*25,np.uint8))
    encoder.release();journal=Journal(root,'e'*64)
    analysis=Analysis(video,2,{'0':dict(label='cached'),'1':dict(label='cached')},'not-a-key',journal,4,4,8)
    response=Response(json.dumps(dict(label='Cooking',description='Visible contents.')))
    with patch.object(urllib.request,'urlopen',return_value=response) as provider:analysis.run()
    assert provider.call_count==6 and len(analysis.samples)==8
    events=[json.loads(line) for line in journal.path.read_text(encoding='utf8').splitlines()]
    starts=[e['payload'] for e in events if e['event_type']=='call_started']
    assert [p['sample_index'] for p in starts]==[2,3,4,5,6,7]
    assert [p['time_s'] for p in starts]==[.5,.75,1,1.25,1.5,1.75]
    assert [p['source_frame_index'] for p in starts]==[2,3,4,5,6,7]
    assert len({p['jpeg_sha256'] for p in starts})==6
    assert analysis.samples['3']['second']==0 and analysis.samples['3']['time_s']==.75
    assert events[-1]['payload']['reused_seconds']==2 and events[-1]['payload']['attempted_calls']==6
print('PASS: native-FPS API sampling, fractional timestamps and cache resume; distinct exact frames; no real provider calls')
