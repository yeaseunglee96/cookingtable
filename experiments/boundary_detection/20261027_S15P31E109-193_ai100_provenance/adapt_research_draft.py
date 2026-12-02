"""Explicit path-free adapter to Task214's RESEARCH-owner metadata DTO; no HTTP/model calls."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import uuid

HERE=Path(__file__).resolve().parent
ALLOWED_SOURCE_HASHES={'dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46',
                       'ab09b7ac840699431b48904af147027add2d71ee3b44cebf2c77082312c4869e',
                       'cc0b550e9a9dac56038754110a063da2a3d4fa1a4b18e28389ed979f4e4feb8d'}


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def adapt(source,campaign,key,expected):
    allowed_roots=[HERE,HERE.with_name('20261027_S15P31E109-193_agy_context_1fps')]
    assert any(source.resolve().is_relative_to(root.resolve()) for root in allowed_roots), 'Only owned exposed research sources'
    assert sha(source)==expected and re.fullmatch('[a-f0-9]{64}',expected)
    draft=read(source);assert draft['schema_version'] in ('robotable.contextual-label-draft.v1','robotable.contextual-event-draft.v2')
    assert draft['status']=='complete' and draft['human_reviewed'] is False and draft['producer']['provider']=='agy'
    assert draft['producer']['provider_actual_model'] is None, 'Transportv1 cannot represent verified actual identity; never erase one'
    assert draft['producer']['requested_model']=='gemini-3.8-flash' and draft['producer']['requested_thinking_level']=='medium'
    info=draft['source'];assert info['video_sha256'] in ALLOWED_SOURCE_HASHES and 0<info['duration_s']<=600
    assert len(draft['observations'])==math.ceil(info['duration_s'])
    protocol=read(source.parent/'protocol.json');request=read(Path(protocol['request_path']))
    assert request['video_sha256']==info['video_sha256'] and sha(Path(protocol['request_path']))==protocol['request_sha256']
    frames=[];proofs={}
    for observation in draft['observations']:
        index=observation['sample_index'];assert index==len(frames)
        job=request['jobs'][index];assert all(observation[k]==job[k] for k in ['frame_sha256','target_time_s','original_pts','original_pts_time_s'])
        assert sha(Path(job['image_absolute_path']))==observation['frame_sha256']
        proof_path=source.parent/'chunks'/f"{observation['chunk_index']:03d}"/'image-tool-evidence.json'
        proof=read(proof_path);assert job['image_absolute_path'] in [p['image_path'] for p in proof['records']]
        assert proof['session_id']==draft['producer']['session_id'] and proof['conversation_id']==draft['producer']['conversation_id']
        proofs[observation['chunk_index']]=sha(proof_path)
        assert type(observation['original_pts']) is int and math.isfinite(observation['original_pts_time_s'])
        assert 0<len(observation['label'])<=200 and 0<len(observation['description'])<=2000
        frames.append({k:observation[k] for k in ['sample_index','frame_sha256','target_time_s','original_pts','original_pts_time_s','label','description']})
        frames[-1]['image_read_receipt_sha256']=proofs[observation['chunk_index']]
    payload={'campaign_id':str(uuid.UUID(campaign)),'schema_version':'robotable.contextual-ai-draft.v1','draft_key':key,
             'source_sha256':info['video_sha256'],'duration_s':info['duration_s'],'sampling_fps':1.0,'draft_state':'complete',
             'human_reviewed':False,'independent_quality_evaluation':False,'requested_model':'gemini-3.8-flash','requested_thinking':'medium',
             'provider_actual_model':None,'provenance':{'kind':'agy-event-first-v2' if draft['schema_version'].endswith('.v2') else 'agy-contextual-label-v1','sha256':expected},'frames':frames}
    text=json.dumps(payload,ensure_ascii=False,allow_nan=False)
    assert not re.search(r'(?i)(?:[a-z]:[\\/]|file://|-----BEGIN [A-Z ]*KEY-----|\bBearer\s+|\b(?:api_key|password|access_token)\s*[:=])',text)
    assert len(text.encode())<=262144
    receipt={'source_schema':draft['schema_version'],'transport_schema':payload['schema_version'],'source_draft_sha256':expected,
             'source_video_sha256':info['video_sha256'],'frames':len(frames),'image_read_receipt_sha256':proofs,
             'provider':'agy','provider_actual_identity':None,'human_reviewed':False,'source_observations_modified':False,
             'event_assertions_retained_in_source_only':draft['schema_version'].endswith('.v2'),
             'scope':'Metadata-only path-free typed transport. No media input_ref/60s bypass. No native import/cache, recipe service inference or new labels.',
             'adapter_code_sha256':sha(Path(__file__)),'model_calls':0}
    return payload,receipt


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--campaign',required=True)
    p.add_argument('--draft-key',required=True);p.add_argument('--expected-draft-sha256',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    assert a.out.resolve().is_relative_to(HERE.resolve()),'Write only owned output'
    payload,receipt=adapt(a.source,a.campaign,a.draft_key,a.expected_draft_sha256);a.out.parent.mkdir(exist_ok=True,parents=True)
    with a.out.open('x',encoding='utf-8') as f:json.dump(payload,f,ensure_ascii=False,indent=2)
    receipt['transport_payload_sha256']=sha(a.out)
    with a.out.with_suffix('.adapter-receipt.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    print(json.dumps({'frames':len(payload['frames']),'payload_sha256':sha(a.out),'source_draft_sha256':receipt['source_draft_sha256'],'human_reviewed':False}))


if __name__=='__main__':main()
