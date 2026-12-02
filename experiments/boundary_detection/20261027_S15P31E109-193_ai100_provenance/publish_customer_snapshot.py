"""One explicit native35 publication under a separately obtained owner grant.

preflight performs only RESEARCH GET and local source checks. publish requires
the actual request/input/grant tuple; no upload, grant, worker or model calls.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.request
import uuid

from adapt_research_draft import adapt

HERE = Path(__file__).resolve().parent
CASE = {'draft_id':'e6e0e56d-7be3-4941-ba24-3bb438d62ab0','revision':1,
        'source_sha256':'cc0b550e9a9dac56038754110a063da2a3d4fa1a4b18e28389ed979f4e4feb8d',
        'native_sha256':'afefa7a836905d7385456fbebfc4defec5dce5376dd6d184d2c3b1daa69910e3',
        'frames':35}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    with path.open('x',encoding='utf-8') as handle:
        json.dump(value,handle,ensure_ascii=False,indent=2)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['preflight','publish'])
    parser.add_argument('--native',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--request-id')
    parser.add_argument('--input-ref')
    parser.add_argument('--authorization-id')
    parser.add_argument('--expected-publication-revision',type=int)
    args=parser.parse_args()
    assert args.native.resolve().is_relative_to(HERE) and args.out.resolve().is_relative_to(HERE)
    intent=args.out.with_suffix('.intent.json')
    assert not args.out.exists() and not intent.exists(),'Existing receipt/intent; inspect outcome, never blindly repeat POST'
    assert sha(args.native)==CASE['native_sha256']
    native=read(args.native)
    assert native['schema_version']=='robotable.contextual-label-draft.v1'
    assert native['status']=='complete' and native['human_reviewed'] is False
    assert native['source']['video_sha256']==CASE['source_sha256'] and len(native['observations'])==35
    user,password=os.environ.get('ROBOTABLE_RESEARCH_USER'),os.environ.get('ROBOTABLE_RESEARCH_PASSWORD')
    assert user and password,'RESEARCH environment credentials required'
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    auth='Basic '+base64.b64encode((user+':'+password).encode()).decode()

    def call(method,path,body=None,key=None):
        headers={'Authorization':auth}
        if body is not None:headers['Content-Type']='application/json'
        if key:headers['Idempotency-Key']=key
        request=urllib.request.Request('http://127.0.0.1:8000'+path,data=body,headers=headers,method=method)
        try:
            with opener.open(request,timeout=15) as response:
                raw=response.read(262145)
                assert len(raw)<=262144
                return response.status,json.loads(raw)
        except urllib.error.HTTPError as error:
            try:value=json.loads(error.read(4096))
            except ValueError:value={'error':{'code':'unparsed_error'}}
            return error.code,value

    status,registered=call('GET','/api/v1/research/drafts/'+CASE['draft_id'])
    assert status==200 and registered['revision']==1 and registered['draft_id']==CASE['draft_id']
    stored=registered['draft']
    expected,_=adapt(args.native,stored['campaign_id'],stored['draft_key'],CASE['native_sha256'])
    assert stored==expected and stored['source_sha256']==CASE['source_sha256']
    assert stored['provenance']=={'kind':'agy-contextual-label-v1','sha256':CASE['native_sha256']}
    receipt={'at':datetime.now(timezone.utc).isoformat(),'operator':'RESEARCH-owner-only',
             'case':CASE,'source_readback_status':status,'all35frame_metadata_labels_exact':True,
             'publisher_code_sha256':sha(Path(__file__)),'human_reviewed':False,
             'independent_quality_evaluation':False,'provider_actual_identity':None,
             'model_calls':0,'grant_created':False,'worker_invoked':False}
    if args.command=='preflight':
        receipt['action']='Source/operator preflight only; no publication POST'
        write(args.out,receipt)
        print(json.dumps({'preflight':'PASS','draft_id':CASE['draft_id'],'frames':35,'publication_posts':0}))
        return
    assert args.request_id and args.input_ref and args.authorization_id
    request_id=str(uuid.UUID(args.request_id));authorization_id=str(uuid.UUID(args.authorization_id))
    assert args.input_ref=='media:'+str(uuid.UUID(args.input_ref.removeprefix('media:')))
    assert args.expected_publication_revision==0,'This operator is restricted to first publication of one agreed new request'
    body={'authorization_id':authorization_id,'request_id':request_id,
          'expected_source_input_ref':args.input_ref,'expected_source_sha256':CASE['source_sha256'],
          'expected_source_artifact_sha256':CASE['native_sha256'],'expected_source_revision':1,
          'expected_publication_revision':0}
    wire=json.dumps(body,separators=(',',':'),allow_nan=False).encode()
    key='native35-publication-'+hashlib.sha256(wire).hexdigest()
    receipt.update(request_body=body,idempotency_key=key,action='Single explicitly authorized publication POST')
    # Durable intent before network: unknown response must not trigger a repeat.
    write(intent,receipt)
    try:
        status,result=call('POST','/api/v1/research/drafts/'+CASE['draft_id']+'/publications',wire,key)
    except (OSError,TimeoutError,ValueError,HTTPException) as error:
        receipt.update(post_status=None,outcome='unknown',error_type=type(error).__name__,
                       rule='No automatic retry/new grant. Inspect actual server/owner state with coordinator.')
        write(args.out,receipt)
        raise SystemExit(1)
    receipt.update(post_status=status,result=result)
    write(args.out,receipt)  # Preserve server outcome before validation assertions.
    if status!=200:
        print(json.dumps({'status':status,'publication':'rejected','code':result.get('error',{}).get('code'),'retry':False}))
        raise SystemExit(1)
    assert set(result)=={'publication_id','request_id','revision','published_at','projection_sha256','projection_bytes','replayed'}
    assert result['request_id']==request_id and result['revision']==1
    assert re.fullmatch('[a-f0-9]{64}',result['projection_sha256']) and 0<result['projection_bytes']<=262144
    print(json.dumps({'status':status,**result,'scope':'Pre-generated AI draft publication, not new model inference; independent CUSTOMER readback still required'}))


if __name__=='__main__':
    main()
