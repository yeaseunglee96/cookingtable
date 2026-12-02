"""Opt-in exact-loopback RESEARCH metadata publication and bounded ownership/replay checks."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import urllib.error
import urllib.request
import uuid

HERE=Path(__file__).resolve().parent


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('payload',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--verify-replay',action='store_true');a=p.parse_args()
    assert a.payload.resolve().is_relative_to(HERE.resolve()) and a.out.resolve().is_relative_to(HERE.resolve())
    assert not a.out.exists() and not a.out.with_suffix('.post.json').exists(),'Existing receipt; inspect it rather than duplicate a publication'
    value=json.loads(a.payload.read_text(encoding='utf-8'));assert value['schema_version']=='robotable.contextual-ai-draft.v1'
    assert value['human_reviewed'] is False and value['independent_quality_evaluation'] is False and value['provider_actual_model'] is None
    approved_counts={
        'dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46':107,
        'ab09b7ac840699431b48904af147027add2d71ee3b44cebf2c77082312c4869e':38,
        'cc0b550e9a9dac56038754110a063da2a3d4fa1a4b18e28389ed979f4e4feb8d':35}
    assert value['source_sha256'] in approved_counts
    assert len(value['frames'])==approved_counts[value['source_sha256']] and a.payload.stat().st_size<=262144
    user,password=os.environ.get('ROBOTABLE_RESEARCH_USER'),os.environ.get('ROBOTABLE_RESEARCH_PASSWORD');assert user and password
    wire=json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode();key='draft-'+hashlib.sha256(wire).hexdigest()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def call(method,path,body=None,role=None,idem=None):
        if role is None:credentials=user+':'+password
        else:
            assert role in ('researcher-b','alice','worker','ops');credentials=role+':fixture-'+role
        headers={'Authorization':'Basic '+base64.b64encode(credentials.encode()).decode()}
        if body is not None:headers['Content-Type']='application/json'
        if idem:headers['Idempotency-Key']=idem
        request=urllib.request.Request('http://127.0.0.1:8000'+path,data=body,headers=headers,method=method)
        try:
            with opener.open(request,timeout=15) as response:return response.status,json.loads(response.read(262144))
        except urllib.error.HTTPError as error:
            try:data=json.loads(error.read(4096))
            except ValueError:data={'error':{'code':'unparsed_error'}}
            return error.code,data
    status,result=call('POST','/api/v1/research/drafts',wire,idem=key)
    receipt={'created_at':datetime.now(timezone.utc).isoformat(),'post_status':status,'result':result,'wire_sha256':hashlib.sha256(wire).hexdigest(),
             'payload_file_sha256':hashlib.sha256(a.payload.read_bytes()).hexdigest(),'idempotency_key':key,'checks':{},'model_calls':0,
             'publisher_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'origin':'http://127.0.0.1:8000'}
    with a.out.with_suffix('.post.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    if status!=200:
        with a.out.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
        raise RuntimeError('Research draft rejected; inspect closed-code receipt; no blind retry')
    identity=str(uuid.UUID(result['draft_id']));status,got=call('GET','/api/v1/research/drafts/'+identity)
    receipt['checks']['owner_get_status']=status;assert status==200
    fetched=got['draft'];assert all(fetched[k]==v for k,v in value.items()),'Readback semantic mismatch'
    receipt['checks'].update(source_sha_matches=fetched['source_sha256']==value['source_sha256'],frames=len(fetched['frames']),
                             frame_metadata_and_labels_exact=True,human_reviewed=fetched['human_reviewed'],
                             independent_quality_evaluation=fetched['independent_quality_evaluation'],provider_actual_model=fetched['provider_actual_model'])
    receipt['owner_response_canonical_sha256']=hashlib.sha256(json.dumps(got,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if a.verify_replay:
        status,replay=call('POST','/api/v1/research/drafts',wire,idem=key)
        assert status==200 and replay['draft_id']==identity and replay['revision']==result['revision'] and replay['replayed'] is True
        receipt['checks']['idempotent_replay']={'status':status,'same_draft_id':True,'same_revision':True,'replayed':True}
    for role in ('researcher-b','alice','worker','ops'):
        status,_=call('GET','/api/v1/research/drafts/'+identity,role=role)
        assert status==(404 if role=='researcher-b' else 403),(role,status)
        receipt['checks'][role+'_get_status']=status
    with a.out.open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    print(json.dumps({'draft_id':identity,'revision':result['revision'],'post':receipt['post_status'],'checks':receipt['checks']}))


if __name__=='__main__':main()
