"""이미지 한 장만 보내는 제한된 Gemini 이해도 관찰. 자동 재시도 없음."""
import argparse,base64,datetime,hashlib,json,os,sys,time,urllib.request,urllib.error,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
RECORDS=ROOT/'docs/handoffs/S15P31E109-249'
MODEL='gemini-3.8-flash'
THINKING='medium'
MAX_CALLS=12
PROMPT='''첨부된 이미지 한 장만 보고 답하세요. 이전 대화와 배경 설명은 없습니다.
이미지에 보이는 글자·대상·연결·방향을 근거로 무엇을 나타내는지 한국어로 설명하세요.
보이지 않는 내용을 추측해서 채우지 말고, 모호한 부분은 uncertainties에 적으세요.
summary: 이미지가 전달하는 내용을 한 문장으로 요약.
entities: 눈에 보이는 주요 대상이나 단계 이름.
relations: 연결된 두 대상(from,to), 관계(meaning), 그림에서 찾은 근거(evidence).
reading_order: 이미지를 읽는 순서. 명확한 순서가 없으면 빈 배열.
runtime_claim: 실제로 진행 중이거나 완료되었다는 정보를 이 이미지에서 확인할 수 있는지와 그 근거.
uncertainties: 이 이미지만으로 알 수 없는 것.
possible_misreadings: 다른 독자가 다르게 해석할 수 있는 부분.
JSON 형식으로만 답하세요.'''
SCHEMA={'type':'OBJECT','properties':{
 'summary':{'type':'STRING'},'entities':{'type':'ARRAY','items':{'type':'STRING'}},
 'relations':{'type':'ARRAY','items':{'type':'OBJECT','properties':{k:{'type':'STRING'} for k in ['from','to','meaning','evidence']},'required':['from','to','meaning','evidence']}},
 'reading_order':{'type':'ARRAY','items':{'type':'STRING'}},'runtime_claim':{'type':'STRING'},
 'uncertainties':{'type':'ARRAY','items':{'type':'STRING'}},'possible_misreadings':{'type':'ARRAY','items':{'type':'STRING'}}},
 'required':['summary','entities','relations','reading_order','runtime_claim','uncertainties','possible_misreadings']}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def write(path,data):
 path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode());temporary.replace(path)
def key():
 sys.path.insert(0,str(ROOT/'tools/labeling_desktop'))
 from ai import read_key
 value=read_key(ROOT.parent/'.env')
 if not value:raise RuntimeError('기존 Gemini API 키를 읽지 못했습니다. 키 값은 출력하지 않았습니다.')
 return value
def evaluate(image,run):
 protocol=json.loads((RECORDS/'protocol.json').read_text(encoding='utf-8'))
 if protocol['prompt_sha256']!=sha(PROMPT.encode()):raise RuntimeError('고정 질문이 변경되었습니다. 새 회차로 분리하세요.')
 if protocol.get('catalog_sha256') and protocol['catalog_sha256']!=sha((ROOT/'tools/visual_assets/catalog.json').read_bytes()):raise RuntimeError('사전 기준·출처 목록이 바뀌었습니다. 초기 파일을 보존하세요.')
 if not image.is_file():raise RuntimeError('등록된 평가 이미지가 없습니다.')
 if image.suffix.lower()!='.png':raise RuntimeError('평가 입력은 PNG 한 장입니다.')
 ledger=RECORDS/'calls.json';lock=RECORDS/'calls.lock';RECORDS.mkdir(parents=True,exist_ok=True)
 # 잠금은 예약 기록에만 사용합니다. 중단된 호출도 한도에 포함합니다.
 fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
 try:
  calls=json.loads(ledger.read_text(encoding='utf-8')) if ledger.exists() else []
  if len(calls)>=MAX_CALLS:raise RuntimeError('첫 회차 12회 호출 한도에 도달했습니다.')
  if any(c['run']==run for c in calls):raise RuntimeError('이미 예약한 실행입니다. 자동 재요청하지 않습니다.')
  call_id=str(uuid.uuid4());raw=image.read_bytes()
  item=dict(call_id=call_id,run=run,image=str(image.relative_to(ROOT)),image_sha256=sha(raw),prompt_sha256=protocol['prompt_sha256'],requested_model=MODEL,requested_thinking=THINKING,started_at=now(),state='reserved')
  calls.append(item);write(ledger,calls)
 finally:os.close(fd);lock.unlink()
 secret=key()
 payload=dict(contents=[dict(role='user',parts=[dict(text=PROMPT),dict(inlineData=dict(mimeType='image/png',data=base64.b64encode(raw).decode()))])],generationConfig=dict(responseMimeType='application/json',responseSchema=SCHEMA,maxOutputTokens=4096,thinkingConfig=dict(thinkingLevel=THINKING)))
 assert len(payload['contents'])==1 and len(payload['contents'][0]['parts'])==2
 request=urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','x-goog-api-key':secret})
 response=None;status=None;started=time.monotonic();error=None
 try:
  with urllib.request.urlopen(request,timeout=100) as result:status=result.status;body=result.read()
 except urllib.error.HTTPError as failure:
  status=failure.code;body=failure.read();failure.close();error='http_error'
 except (OSError,urllib.error.URLError,TimeoutError):body=b'';error='transport_error'
 original_sha=sha(body);safe=body.replace(secret.encode(),b'[REDACTED]');redacted=safe!=body
 raw_path=RECORDS/'responses'/f'{run}.raw.json';raw_path.parent.mkdir(parents=True,exist_ok=True);raw_path.write_bytes(safe)
 try:response=json.loads(safe)
 except (ValueError,UnicodeError):response=None
 obj=response if isinstance(response,dict) else {}
 text='';observation=None
 if not error:
  try:
   candidate=obj['candidates'][0]
   text=''.join(part.get('text','') for part in candidate['content']['parts'] if not part.get('thought'))
   observation=json.loads(text)
   if candidate.get('finishReason')!='STOP' or not isinstance(observation,dict) or not all(k in observation for k in SCHEMA['required']):raise ValueError('incomplete')
  except (KeyError,IndexError,TypeError,ValueError):error='invalid_or_incomplete_response';observation=None
 receipt=dict(item,finished_at=now(),wall_s=round(time.monotonic()-started,3),http_status=status,state='accepted' if observation is not None else 'failed',error=error,actual_model=obj.get('modelVersion'),actual_thinking=None,response_id=obj.get('responseId'),usage=obj.get('usageMetadata'),billed_cost=None,raw_response_sha256=original_sha,redacted=redacted,raw_response=response,raw_text=None if response is not None else safe.decode('utf-8',errors='replace'),observation=observation,context_sent=False,images_sent=1,explicit_cache=False)
 write(RECORDS/'responses'/f'{run}.json',receipt)
 print(json.dumps(dict(run=run,http=status,state=receipt['state'],actual_model=receipt['actual_model'],wall_s=receipt['wall_s'],usage=receipt['usage']),ensure_ascii=True),flush=True)
 if error:raise RuntimeError('호출 실패를 보존했습니다. 모델 변경·자동 재시도는 하지 않습니다.')
 return receipt
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',type=Path,required=True);p.add_argument('--run',required=True);a=p.parse_args()
 if not a.run.replace('-','').replace('_','').isalnum():p.error('실행 이름에는 영숫자와 - _ 만 사용하세요.')
 evaluate(a.image.resolve(),a.run)
