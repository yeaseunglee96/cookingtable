"""Finite subset-only duplicate suppression of existing native additions."""
from pathlib import Path
import argparse,subprocess,traceback
import numpy as np
import compare as c
import native_extension_union as n
H=c.H;R=c.R;dump=n.dump
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Can near-duplicate native-extension candidates be suppressed without losing any parent validation recall or precision?',
 'motivation':'Actual train-only case07/08 are exact AIreference times but unmatched because neighboring3s-away candidates occupied the reference; this motivates redundancy testing,not semanticGT or population inference.',
 'rule':'Preserve all protected18Dcommonunion predictions. Start ONLY with1818previously selected native additions,keep score>=threshold then greedy NMS by descending frozenlambda.001 score,earlier-time tie,minimum separationradius; no newpeaks/locations/weights/fitting. Protectedcommon not suppressed.',
 'configs':[{'radius':r,'score_threshold':t} for r in (3.,4.,5.) for t in (.65,.7,.75,.8,.85)],
 'selection':'validation19 only, P>=previous native-extensionP,R>=itsR,F1>itsF1;highestF1,lowerFP,feweradditions,largerradius,higherthreshold. radius3/.65 identity control must equal parent. None feasible=>keep parentresearch policy,operatingMobile unchanged.',
 'support':'same native mask i-4..i+3,common protected i-11..i+8,refs5008/val581 unchanged; no newsupport expansion; points remain outside common and>3s fromprotectedcommon;primary3s report1/3/5s maxone-to-one matching.',
 'scope':'Initial125/96originals only;validation19 selection;train106 descriptive afterfreeze;historical4 feature/target/score/selection/evaluationexcluded;AIpseudo-label source and explicituserauthorization preserved,never humanGT.',
 'budget':'15fixed subsetpolicies,zerooptimizer/encoder/decode/download/API/paid/environment/serverchange;STOPbetweenconfig;no widening after outcomes.',
 'exposure':'sixthfamily15plusfive75=90plannedconfig evaluations,not deduplicatedunique policies orwholeprojectcount;repeateddevelopmentvalidation19,notindependent evaluation.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'native_extension_union.py',H/'short_linear.py',H/'linear_union.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
 'parent_predictions_sha256':c.sha(H/'runs/native_extension_union_v1/predictions.json'),'parent_results_sha256':c.sha(H/'runs/native_extension_union_v1/results.json'),'parent_verification_sha256':c.sha(H/'runs/native_extension_union_verification_v1/verification.json'),'score_file_sha256':c.sha(H/'runs/short_linear_v1/l2_0p001_scores.npz'),'paid_calls':0,'promotion_allowed':False}
def subset(items,parent,scores,radius,threshold):
 rows=[]
 for i in items:
  p=parent[i['id']];protected=p['parent_common_predictions'];previous=p['added_extension_predictions'];values={at:float(scores[i['id']][int(np.flatnonzero(i['times']==at)[0])]) for at in previous};ordered=sorted((t for t in previous if values[t]>=threshold),key=lambda t:(-values[t],t));kept=[]
  for at in ordered:
   if all(abs(at-b)>=radius-1e-9 for b in kept):kept.append(at)
  kept=sorted(kept);assert set(kept)<=set(previous)
  rows.append({'id':i['id'],'original':i['original'],'split':i['split'],'references':i['references'],'short':i['short'],'eligible_samples':int(i['native_mask'].sum()),'protected_common_predictions':protected,'parent_extension_predictions':previous,'kept_extension_predictions':kept,'predictions':{'deduped_union':sorted(protected+kept)}})
 return rows
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='dedupe_native_union_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'dedupe_native_union_freeze.json';assert not p.exists();dump(p,design());print('DEDUPE_NATIVE_FROZEN_NO_EVAL');return
 assert a.code_commit;protocol=c.read(H/'dedupe_native_union_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True})
 try:
  assert c.sha(H/'runs/native_extension_union_v1/predictions.json')==protocol['parent_predictions_sha256'] and c.sha(H/'runs/native_extension_union_v1/results.json')==protocol['parent_results_sha256'] and c.sha(H/'runs/short_linear_v1/l2_0p001_scores.npz')==protocol['score_file_sha256'];items=n.load(out);val=[i for i in items if i['split']=='validation'];parent={x['id']:x for x in c.read(H/'runs/native_extension_union_v1/predictions.json')};assert len(items)==125 and len(val)==19
  with np.load(H/'runs/short_linear_v1/l2_0p001_scores.npz',allow_pickle=False) as z:scores={i['id']:z[i['id']].copy() for i in items}
  reference=c.read(H/'runs/native_extension_union_v1/results.json')['validation']['micro']['3'];table=[];raw=[]
  for config in protocol['configs']:
   if (H/'STOP').exists():raise InterruptedError('STOPbetweendedupeconfigs')
   rows=subset(val,parent,scores,config['radius'],config['score_threshold']);result=c.metric(rows,'deduped_union');m=result['micro']['3'];feasible=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12
   if config=={'radius':3.,'score_threshold':.65}:assert all(x['predictions']['deduped_union']==parent[x['id']]['predictions']['extended_union'] for x in rows) and m==reference
   table.append({**config,'micro':result['micro'],'added':sum(len(x['kept_extension_predictions']) for x in rows),'feasible':feasible});raw.append({'config':config,'rows':rows})
  dump(out/'validation_candidates.json',table);dump(out/'validation_predictions.json',raw);good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['radius'],x['score_threshold'])) if good else None
  dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'reference_native_extension_validation':reference,'candidate_table_sha256':c.sha(out/'validation_candidates.json'),'six_family_config_evaluations':90,'historical4_optimized':False})
  rows=subset(items,parent,scores,selected['radius'],selected['score_threshold']) if selected else [];results={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'deduped_union') for scope in ('all_development','train','validation')} if selected else {}
  dump(out/'predictions.json',rows);dump(out/'results.json',results);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','selected':selected,'feasible':len(good),'new_config_evaluations':15,'six_family_config_evaluations':90,'identity_control_passed':True,'new_training':False,'historical4_loaded':False,'promotion_allowed':False,'paid_calls':0})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'native_dedupe_verifying','state':'VERIFYING','run_id':a.run,'current_action':'지원확대추가후보만중복억제15설정완료·독립검산중','progress':{'completed':15,'total':15,'unit':'사전설정'},'latest_result':{'selected':selected,'feasible':len(good),'six_family_config_evaluations':90,'paid_calls':0},'evidence_paths':['dedupe_native_union_freeze.json',f'runs/{a.run}/selection_freeze.json'],'next_action':'보호예측/부분집합/NMS/매칭검산·성공실패MR보존','limitations':['AI의사라벨탐색','반복개발검증19','운영교체0']})
  print(__import__('json').dumps({'selected':selected,'feasible':len(good),'metrics':{k:v['micro']['3'] for k,v in results.items()}},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
