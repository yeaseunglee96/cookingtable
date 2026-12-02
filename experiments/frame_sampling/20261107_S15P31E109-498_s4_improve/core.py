"""시간 관측을 보존하는 S4 입력과 구간 연결. 외부 모델 호출 없음."""
import json
from pathlib import Path
FIELDS=('verb','object','state','visibility')
def save(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=1));t.replace(p)
def chunks(rows,n,offset=0):
 for start in ([0]+list(range(offset,n,240)) if offset else range(0,n,240)):
  end=min(n,offset if offset and start==0 else start+240)
  core=[r for r in rows if start<=r['t']<end]
  if not core:raise ValueError('Missing core observations')
  yield {'start':start,'end':end,'times':[r['t'] for r in core], 'rows':[r for r in rows if max(0,start-60)<=r['t']<min(n,end+12)]}
def prompt(c):
 groups=[]
 for r in c['rows']:
  key=[r.get(k,'') for k in FIELDS]
  if groups and groups[-1]['values']==key:groups[-1]['times'].append(r['t'])
  else:groups.append({'times':[r['t']],'values':key})
 return ('Prioritize short observed additions, pours, transfers and food preparation over utensil handling. Preserve all such facts when possible, in chronological order. Do not turn reaching for spice into seasoning, or stirring noodles into adding noodles. Group point observations into cooking phases. Preserve brief additions, merge repeated handling. '
 'Never invent ingredients, quantities, heat or doneness. Point observations do not prove continuous action. '
 'Return JSON with continues_previous (whether first core phase began before core start), first_step (brief English phase description, up to 240 characters), '
 'boundaries (up to 24 objects with start and step). The first phase starts at the first core timestamp automatically. '
 'Include only additional changes INSIDE core; use supplied core timestamps. Context is for deciding continuity only. '
 'Every phase description must use observed verb/object facts only. Process the entire core. '
 'Columns: times in seconds; values = verb, object, state, visibility.\n'
 +json.dumps({'core_start':c['start'],'core_end':c['end'],'valid_core_times':c['times'],'observations':groups},separators=(',',':')))
def schema(c):
 return {'type':'object','additionalProperties':False,'required':['continues_previous','first_step','boundaries'],'properties':{
 'continues_previous':{'type':'boolean'},'first_step':{'type':'string','minLength':1,'maxLength':240},
 'boundaries':{'type':'array','maxItems':24,'items':{'type':'object','additionalProperties':False,'required':['start','step'],'properties':{'start':{'type':'integer','enum':c['times'][1:] or [-1]},'step':{'type':'string','minLength':1,'maxLength':240}}}}}}
CRITICAL={'add','pour','transfer','season','coat'}
FOOD={'cut','peel','whisk','beat','mix','stir','press_food','flip','wash_food'}
def facts_in(rows,start,end):
 seen={}
 for r in rows:
  fact=' '.join(str(r.get(k,'')).strip() for k in ('verb','object')).strip()
  if start<=r['t']<end and r.get('visibility')=='observed' and r.get('verb') not in ('','none','idle'):
   seen.setdefault(fact,{'fact':fact,'t':r['t'],'verb':r['verb']})
 return list(seen.values())
def grounded(rows,start,end):
 facts=facts_in(rows,start,end)
 food=[x for x in facts if x['verb'] in CRITICAL|FOOD]
 use=food or facts
 ranked=sorted(use,key=lambda x:(0 if x['verb'] in CRITICAL else 1,x['t']))[:8]
 selected=sorted(ranked,key=lambda x:x['t'])
 result=[]
 for x in selected:
  if len('; '.join(result+[x['fact']]))<=240:result.append(x['fact'])
 return '; '.join(result) or 'No clear food action observed'

def missing_critical(c,value):
 text='; '.join([value['first_step']]+[x['step'] for x in value['boundaries']]).lower()
 return [x['fact'] for x in facts_in(c['rows'],c['start'],c['end']) if x['verb'] in CRITICAL and x['fact'].lower() not in text]

def target(c,ref,rows):
 s=c['times'][0];active=max((x for x in ref['steps'] if x['start']<=s),key=lambda x:x['start'])
 boundaries=[];audit=[]
 for x in ref['steps']:
  if s<x['start']<c['end']:
   t=min(c['times'],key=lambda t:abs(t-x['start']))
   if t==s:
    audit.append({'original':x,'mapped_start':t,'quantization_error_s':t-x['start'],'merged_with_core_first':True});continue
   boundaries.append({'start':t,'step':grounded(rows,t,min(x['end'],c['end']))})
   audit.append({'original':x,'mapped_start':t,'quantization_error_s':t-x['start']})
 if len(boundaries)>24:raise ValueError('Teacher boundary cap exceeded; no truncation allowed')
 unique={}
 for b in boundaries:
  if b['start'] in unique:unique[b['start']]['step']=(unique[b['start']]['step']+'; '+b['step'])[:240]
  else:unique[b['start']]=b
 boundaries=list(unique.values())
 return {'continues_previous':s>0 and active['start']<s,'first_step':grounded(rows,s,min(active['end'],c['end'])),'boundaries':boundaries},audit

def stitch(parts,n):
 steps=[];seams=[];normalization=[];raw_starts=[]
 for c,v in parts:
  b=v['boundaries'];ts=[x['start'] for x in b]
  if not set(ts)<=set(c['times'][1:]):raise ValueError('Boundary outside observed core timestamps')
  if ts!=sorted(set(ts)):
   unique={}
   for item in b:unique.setdefault(item['start'],item)
   b=[unique[t] for t in sorted(unique)];normalization.append({'core':c['start'],'raw_starts':ts,'canonical_starts':[x['start'] for x in b],'duplicates_removed':len(ts)-len(b)})
  if steps and not v['continues_previous']:raw_starts.append(c['times'][0])
  raw_starts.extend(ts)
  if not steps or not v['continues_previous']:steps.append({'start':c['times'][0],'step':v['first_step'],'source':'core_first','summary_parts':[{'core_start':c['start'],'text':v['first_step']}]})
  elif c['start']>0:
   seams.append(c['start']);current=steps[-1];current['summary_parts'].append({'core_start':c['start'],'text':v['first_step']})
   clauses=[]
   for part in current['summary_parts']:
    for clause in part['text'].split(';'):
     clause=clause.strip()
     if clause and clause not in clauses:clauses.append(clause)
   current['step']='; '.join(clauses)
  steps.extend(dict(x,source='predicted_boundary',summary_parts=[{'core_start':c['start'],'text':x['step']}]) for x in b)
 for i,s in enumerate(steps):s['end']=steps[i+1]['start'] if i+1<len(steps) else n
 return {'steps':steps,'seams_merged':seams,'seconds':n,'all_cores_processed':True,'human_reviewed':False,'normalization':normalization,'raw_contract_valid':not normalization,'raw_boundary_starts':raw_starts}

def pack_tokens(tokenizer,user,answer):
 """추론 때의 접두부를 그대로 보존하고 정답·종료 토큰만 손실로 학습한다."""
 prefix=tokenizer.apply_chat_template([{'role':'user','content':user}],tokenize=True,return_dict=False,add_generation_prompt=True,enable_thinking=False)
 response=tokenizer.encode(json.dumps(answer,separators=(',',':')),add_special_tokens=False)
 if tokenizer.eos_token_id is None:raise ValueError('EOS token missing')
 return {'ids':prefix+response+[tokenizer.eos_token_id],'prefix':len(prefix)}

def unsupported_clauses(c,value):
 observed={x['fact'].lower() for x in facts_in(c['rows'],c['start'],c['end'])}
 texts=[value['first_step']]+[x['step'] for x in value['boundaries']]
 return [clause.strip() for text in texts for clause in text.lower().split(';') if clause.strip() not in observed and clause.strip()!='no clear food action observed']
