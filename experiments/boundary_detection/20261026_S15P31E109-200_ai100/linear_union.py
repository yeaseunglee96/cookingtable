"""Separate finite complementarity question; reuse failed-family scores unchanged."""
import argparse,subprocess,json,time,traceback
from pathlib import Path
import numpy as np
import compare as c
H=c.H;R=c.R
def dump(p,x):
 for i in range(40):
  try:return c.dump(p,x)
  except PermissionError:
   if i==39:raise
   time.sleep(min(.025*(i+1),.5))
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Can the frozen trained18D scores complement unchanged Mobile predictions although the standalone family failed its P/R gate?',
  'exposure':'New hypothesis after standalone15-policy failure; same repeatedly exposed validation19,not new independent evidence; cumulative family policy count30,do not claim a fresh holdout',
  'rule':'Keep every frozen Mobile prediction. Add trained18D local-peak/NMS3 candidate only when farther than3s from ALL Mobile predictions; no baseline deletion/reweighting,common support only.',
  'configs':[{'lambda':r,'threshold':t} for r in (.001,.01,.1) for t in (.2,.35,.5,.65,.8)],
  'selection':'validation19 only; P>=frozenMobileP,R>=frozenMobileR,F1>baselineF1; choose highestF1,lowerFP,feweradded,strongerL2,higherthreshold. None feasible =>frozenMobile fallback.',
  'scope':'Initial125/96originals only;train106 descriptive evaluation after selection freeze;historical4 excluded from feature/target/score assembly and every fitting/selection/evaluation use;officialfinal6 registryunknown.',
  'mask':'Exactly same common i-11..i+8 and allpoint-valid refs inFN;no native/point sensitivity tuning;primary3s,report1/3/5s matching',
  'budget':'15 fixed reuse policies,zero optimizer/encoder/decode/newfeature/modelAPI/paid/server change;stopafterone finitegrid,STOPbetweenclips/configs;no wider thresholds after outcomes',
  'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
  'baseline_predictions_sha256':c.sha(H/'runs/frozen_compare_v2/predictions.json'),'baseline_results_sha256':c.sha(H/'runs/frozen_compare_v2/results.json'),
  'parent_standalone_verification_sha256':c.sha(H/'runs/short_linear_verification_v1/verification.json'),
  'score_files':{str(r):{'path':'runs/short_linear_v1/l2_'+str(r).replace('.','p')+'_scores.npz','sha256':c.sha(H/'runs/short_linear_v1'/('l2_'+str(r).replace('.','p')+'_scores.npz'))} for r in (.001,.01,.1)},'paid_calls':0,'promotion_allowed':False}
def load(out):
 raw=c.read(H/'runs/frozen_compare_v2/predictions.json')['strict'];assert len(raw)==125
 alloc={x['clip_sha256']:x for x in c.read(H/'runs/allocation_v2/allocation.json')};fm={x['id']:x for x in c.read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in c.read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items=[];checks=[]
 for row in raw:
  if (H/'STOP').exists():raise InterruptedError('STOP inunionload')
  id=row['id'];x=alloc[id];assert x['allocation']!='test';fp=R/fm[id]['path'];assert c.sha(fp)==fm[id]['sha256']
  with np.load(fp,allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy()
  assert c.sha(R/x['project_path'])==x['project_sha256'];p=c.read(R/x['project_path']);g=guards[id];m={'duration_s':x['duration_s'],'segments':p['segments'],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s'],'boundary_times_s':[b['at_s'] for b in g['boundary_candidates']]}
  assert c.NS['eligible_boundaries'](m).tolist()==row['references'];mask=c.mask_for(t,s,v,m,True);assert int(mask.sum())==row['eligible_samples']
  items.append({**row,'times':t,'mask':mask,'baseline_predictions':row['predictions']['mobile']})
  checks.append({'id':id,'split':row['split'],'original':row['original'],'feature_sha256':fm[id]['sha256'],'eligible_samples':int(mask.sum()),'baseline_prediction_count':len(row['predictions']['mobile'])})
 dump(out/'input_checks.json',checks);return items
def combine(items,scores,threshold):
 rows=[]
 for i in items:
  base=i['baseline_predictions'];proposal=c.NS['peaks'](i['times'],scores[i['id']],i['mask'],threshold,3.);add=[p for p in proposal if all(abs(p-b)>3 for b in base)];pred=sorted(base+add)
  rows.append({'id':i['id'],'original':i['original'],'split':i['split'],'references':i['references'],'short':i['short'],'eligible_samples':i['eligible_samples'],'baseline_predictions':base,'added_predictions':add,'predictions':{'union':pred}})
 return rows
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--run',default='linear_union_v1');ap.add_argument('--code-commit');a=ap.parse_args()
 if a.freeze_only:
  p=H/'linear_union_freeze.json';assert not p.exists();dump(p,design());print('UNION_FROZEN_NO_SCORING');return
 assert a.code_commit;protocol=c.read(H/'linear_union_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True})
 try:
  assert c.sha(H/'runs/frozen_compare_v2/predictions.json')==protocol['baseline_predictions_sha256'];items=load(out);val=[i for i in items if i['split']=='validation'];assert len(val)==19;baseline=c.read(H/'runs/frozen_compare_v2/results.json')['strict']['validation']['mobile']['micro']['3'];scores={}
  for r,obj in protocol['score_files'].items():
   assert c.sha(H/obj['path'])==obj['sha256']
   with np.load(H/obj['path'],allow_pickle=False) as z:scores[float(r)]={i['id']:z[i['id']].copy() for i in items}
  candidates=[];raw=[]
  for config in protocol['configs']:
   if (H/'STOP').exists():raise InterruptedError('STOPbetweenunionconfigs')
   rows=combine(val,scores[config['lambda']],config['threshold']);result=c.metric(rows,'union');m=result['micro']['3'];added=sum(len(i['added_predictions']) for i in rows)
   assert m['tp']>=baseline['tp'];feasible=m['precision']>=baseline['precision'] and m['recall']>=baseline['recall'] and m['f1']>baseline['f1']+1e-12
   candidates.append({**config,'micro':result['micro'],'added':added,'feasible':feasible});raw.append({'config':config,'rows':rows,'result':result})
  dump(out/'validation_candidates.json',candidates);dump(out/'validation_predictions.json',raw);good=[v for v in candidates if v['feasible']]
  selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['lambda'],x['threshold'])) if good else None
  dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'baseline_validation':baseline,'validation_table_sha256':c.sha(out/'validation_candidates.json'),'historical4_optimized':False,'training':False})
  results={};allrows=[]
  if selected:
   allrows=combine(items,scores[selected['lambda']],selected['threshold']);results={scope:c.metric([i for i in allrows if scope=='all_development' or i['split']==scope],'union') for scope in ('all_development','train','validation')}
  dump(out/'predictions.json',allrows);dump(out/'results.json',results);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','policies':15,'feasible':len(good),'selected':selected,'fallback':selected is None,'source_commit':a.code_commit,'new_training':False,'historical4_feature_target_score_clips':0,'promotion_allowed':False})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'linear_union_verifying','state':'VERIFYING','run_id':a.run,'current_action':'고정 Mobile 예측을 보존하는15개결합정책 확인 완료,독립검산중','progress':{'completed':15,'total':15,'unit':'결합 정책'},'latest_result':{'selected':selected,'feasible':len(good),'historical4_optimized':False,'promotion_allowed':False},'evidence_paths':[f'runs/{a.run}/selection_freeze.json',f'runs/{a.run}/completion.json','linear_union_freeze.json'],'next_action':'추가후보/원예측보존/매칭/조건검산·성공실패모두MR96보존','limitations':['반복노출개발19선택','미검수AI참조','지원26.166%·관측상한50.839%','운영채택0']})
  print(json.dumps({'selected':selected,'feasible':len(good),'metrics':{s:v['micro']['3'] for s,v in results.items()}},indent=2))
 except BaseException:
  dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
