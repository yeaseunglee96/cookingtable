"""승인된 공동 검토의 공개 최종 답변과 요청 상태만 보관한다."""
import argparse
import datetime
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--request', required=True)
parser.add_argument('--round', type=int, required=True)
parser.add_argument('--transcript-at')
args = parser.parse_args()
base = Path.home()/'.axmap/bridge'
request = json.loads((base/'requests'/(args.request+'.json')).read_text(encoding='utf-8'))
session = json.loads((base/'sessions'/(request['to']+'.json')).read_text(encoding='utf-8'))
result = {k: request[k] for k in ['id','to','fromSession','state','createdAt','deliveredAt','completedAt','error'] if k in request}
result.update(round=args.round, provider=session['provider'], conversation_id=session['conversationId'],
    collected_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
if request['state'] == 'completed':
    result.update(collection_method='axMap 완료 결과', reply=request['result'])
elif args.transcript_at:
    rows = [json.loads(line) for line in Path(session['transcript']).read_text(encoding='utf-8').splitlines() if line.strip()]
    matches = [row for row in rows if row.get('type')=='assistant' and row.get('timestamp')==args.transcript_at]
    if len(matches) != 1:
        raise SystemExit('지정한 공개 응답을 유일하게 확인하지 못했습니다.')
    text = '\n'.join(block.get('text','') for block in matches[0].get('message',{}).get('content',[]) if block.get('type')=='text')
    if not text.strip():
        raise SystemExit('공개 최종 텍스트가 없습니다. 사고 과정이나 도구 입력은 수집하지 않습니다.')
    result.update(collection_method='요청 상태와 구분해 원래 대화의 공개 최종 텍스트를 직접 대조',
        transcript_answer_at=args.transcript_at, reply=text)
else:
    raise SystemExit('완료 결과가 없습니다. 접수만으로 응답을 만들지 않습니다.')
file = Path(__file__).resolve().parent/f'review-round{args.round}-reply.json'
file.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:result.get(k) for k in ['round','id','state','conversation_id','collection_method']},ensure_ascii=False))
