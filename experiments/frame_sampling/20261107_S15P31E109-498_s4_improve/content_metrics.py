"""S3 명시 관측에 대한 입력 충실도 진단. 영상 사실 정답이나 의미 정확도가 아니다."""
CRITICAL={'add','pour','transfer','season','coat'}
def episodes(rows):
 out=[];last={}
 for r in rows:
  if r.get('visibility')!='observed' or r.get('verb') not in CRITICAL:continue
  key=(r['verb'],r.get('object',''))
  if key in last and r['t']-last[key]['end']<=3:last[key]['end']=r['t']+3
  else:
   x={'start':r['t'],'end':r['t']+3,'fact':' '.join(key).strip()};out.append(x);last[key]=x
 return out

def support(recipe,rows):
 events=episodes(rows);steps=recipe.get('steps',[]);matched=[];missing=[]
 for e in events:
  # 실제 사건과 겹치는 예측 단계에서만 인정한다. 경계를 맞추는 채점은 아니다.
  ok=any(s['start']<e['end'] and s['end']>e['start'] and e['fact'].lower() in s['step'].lower() for s in steps)
  (matched if ok else missing).append(e)
 unsupported=[];clauses=0
 for s in steps:
  observed={' '.join((r.get('verb',''),r.get('object',''))).strip().lower() for r in rows if s['start']<=r['t']<s['end'] and r.get('visibility')=='observed'}
  for x in s['step'].lower().split(';'):
   x=x.strip()
   if x and x!='no clear food action observed':
    clauses+=1
    if x not in observed:unsupported.append({'start':s['start'],'end':s['end'],'text':x})
 return {'matched':len(matched),'reference':len(events),'coverage':0.0 if recipe.get('failed') else (len(matched)/len(events) if events else 1.0),'missing':missing,'unsupported_exact_clauses':unsupported,'clauses':clauses,'warning':'입력 문자열 진단. 동의어·재료 동일성·의미 관계의 정확도를 보장하지 않음.'}
