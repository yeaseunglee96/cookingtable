"""기존 S4 경계·문구를 보존하며 S3 근거가 있는 빠진 음식 행동을 덧붙인다."""
import argparse,copy,json,time
from pathlib import Path
from core import save
from content_metrics import support
HERE=Path(__file__).parent
FOOD={'add','pour','transfer','season','coat','cut','peel','whisk','beat','mix','stir','press_food','flip','wash_food','arrange','serve','plate'}
NONFOOD_PREP={'cloth','paper','paper towel','towel','knife','spoon','ladle','faucet','cutting board','board','counter','sink'}

def enrich(base,rows,content=None):
 out=copy.deepcopy(base)
 for step in out['steps']:
  original=step['step'];existing={x.strip().lower() for x in original.split(';')};facts={};excluded=[]
  for r in rows:
   if not step['start']<=r['t']<step['end'] or r.get('visibility')!='observed' or r.get('verb') not in FOOD:continue
   fact=' '.join((r['verb'],r.get('object',''))).strip()
   if r['verb'] in {'cut','peel','press_food','coat','whisk','beat','mix','arrange','serve','plate'} and r.get('object','').lower() in NONFOOD_PREP:
    excluded.append({'t':r['t'],'fact':fact,'reason':'도구·천 대상 준비 동작은 레시피 음식 행동으로 자동 추가하지 않음'});continue
   if content is not None and not any(s['start']<=r['t']<s['end'] and fact.lower() in {x.strip().lower() for x in s['step'].split(';')} for s in content['steps']):continue
   facts.setdefault(fact,[]).append(r['t'])
  additions=[{'fact':fact,'observed_times':times,'source':'fixed S3 AI observations, not independently verified video facts'} for fact,times in facts.items() if fact.lower() not in existing]
  step['original_step']=original;step['evidence_additions']=additions;step['excluded_candidates']=excluded;step['step']=original
  # 원문을 지우지 않고 근거 있는 추가 사실만 뒤에 붙인다.
  if additions:step['step']=original+'; '+'; '.join(x['fact'] for x in additions)
 assert [(x['start'],x['end']) for x in out['steps']]==[(x['start'],x['end']) for x in base['steps']]
 assert all(x['step'].startswith(x['original_step']) for x in out['steps'])
 out['enrichment']={'mode':'S3_fact_guard' if content is None else 'model_suggested_S3_supported','boundaries_frozen':True,'original_wording_preserved':True,'new_model_calls':0,'human_reviewed':False,'scope':'observed clip only'}
 return out

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='v3');a=ap.parse_args();data=json.loads((HERE/'dev_inputs.json').read_text())['clips'];root=HERE/'runs'/a.run/'pod/out';results={};started=time.perf_counter()
 for mode in ['learned_merge','fact_guard']:
  vals={};chars0=chars1=0;added=0
  for clip,d in data.items():
   base=json.loads((root/'recipes_initial/base'/f'{clip}.json').read_text());content=json.loads((root/'recipes_initial/ep2'/f'{clip}.json').read_text()) if mode=='learned_merge' else None
   out=enrich(base,d['rows'],content);save(HERE/'runs'/a.run/mode/(clip+'.json'),out);vals[clip]=support(out,d['rows']);chars0+=sum(len(x['step']) for x in base['steps']);chars1+=sum(len(x['step']) for x in out['steps']);added+=sum(len(x['evidence_additions']) for x in out['steps'])
  ids=list(data);results[mode]={'development6_macro_support':sum(vals[x]['coverage'] for x in ids[:6])/6,'confirmation4_macro_support':sum(vals[x]['coverage'] for x in ids[6:])/4,'per_clip':vals,'boundary_metrics':'identical to v3 base initial by exact start/end invariants','original_characters':chars0,'enriched_characters':chars1,'added_fact_phase_pairs':added,'new_model_calls':0}
 save(HERE/'preservation_result.json',{'posthoc':True,'human_reviewed':False,'results':results,'cpu_elapsed_s':time.perf_counter()-started,'scope':'exact support diagnostics; direct copying baseline is not learned recipe accuracy; no model re-selection from confirmation','recommendation':'preserve existing grouping and wording, prefer cheap S3 evidence guard for missing facts; new weights remain content research candidates'})
 print(json.dumps({k:{a:b for a,b in v.items() if a!='per_clip'} for k,v in results.items()},ensure_ascii=False))
if __name__=='__main__':main()
