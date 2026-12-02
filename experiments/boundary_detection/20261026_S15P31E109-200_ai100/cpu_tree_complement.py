"""Separate finite complementarity hypothesis; no retraining after tree failure."""
from pathlib import Path
import argparse,subprocess,traceback
import numpy as np
import compare as c
import native_extension_union as n
H=c.H;R=c.R;dump=n.dump
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Although CPUtree replacement failed its precision gate, can frozen tree scores recover complementary events while preserving all selectedlinear native predictions?',
 'rule':'Protect every priorlinear native prediction (common+1818native additions). For each frozenCPUtree score,find peaks/NMS3 under same native mask,discard commoncenters,and add only >3sec fromALLprotectednative predictions. No prediction deletion/reweighting/newfitting/support change.',
 'configs':[{'max_leaf_nodes':l,'threshold':t} for l in (7,15,31) for t in (.2,.35,.5,.65,.8)],
 'selection':'validation19 only,P>=priorlinear nativeP,R>=itsR,F1>itsF1;highestF1,lowerFP,feweradded,fewerleaves,higherthreshold. None=>keep priorresearch/operatingMobile. Freeze before train/all125descriptive metrics.',
 'scope':'Initial125/96originals,refs5008/validation581;historical4 feature/target/score/selection/evaluationexcluded;AI100userauthorizedpseudo-label provenance/flags unchanged;officialfinal6unknown.',
 'budget':'15fixed existingCPUscore policies;zero newfit/modelpredict/encoder/decode/download/API/paid/server/environment;STOPbetweenconfigs;do not widen after outcome.',
 'exposure':'eighthfamily15plusprior105=120plannedconfig evaluations,notdeduplicatedunique policies/wholeprojectcount;repeatedvalidation19,notindependent evaluation.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'native_extension_union.py',H/'short_linear.py',H/'linear_union.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
 'parent_predictions_sha256':c.sha(H/'runs/native_extension_union_v1/predictions.json'),'parent_results_sha256':c.sha(H/'runs/native_extension_union_v1/results.json'),'cpu_tree_verification_sha256':c.sha(H/'runs/cpu_tree_native_verification_v1/verification.json'),'score_files':{str(l):{'path':f'runs/cpu_tree_native_union_v1/leaves{l}_scores.npz','sha256':c.sha(H/'runs/cpu_tree_native_union_v1'/f'leaves{l}_scores.npz')} for l in (7,15,31)},'paid_calls':0,'promotion_allowed':False}
def combine(items,parent,scores,threshold):
 rows=[]
 for i in items:
  base=parent[i['id']]['predictions']['extended_union'];candidates=c.NS['peaks'](i['times'],scores[i['id']],i['native_mask'],threshold,3.);extra=[]
  for at in candidates:
   j=int(np.flatnonzero(i['times']==at)[0])
   if i['extension_mask'][j] and all(abs(at-b)>3 for b in base):extra.append(at)
  rows.append({'id':i['id'],'original':i['original'],'split':i['split'],'references':i['references'],'short':i['short'],'eligible_samples':int(i['native_mask'].sum()),'protected_native_predictions':base,'added_tree_predictions':extra,'predictions':{'complementary_union':sorted(base+extra)}})
 return rows
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='cpu_tree_complement_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'cpu_tree_complement_freeze.json';assert not p.exists();dump(p,design());print('CPU_TREE_COMPLEMENT_FROZEN_NO_EVAL');return
 assert a.code_commit;protocol=c.read(H/'cpu_tree_complement_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True})
 try:
  assert c.sha(H/'runs/native_extension_union_v1/predictions.json')==protocol['parent_predictions_sha256'] and c.sha(H/'runs/native_extension_union_v1/results.json')==protocol['parent_results_sha256'] and c.sha(H/'runs/cpu_tree_native_verification_v1/verification.json')==protocol['cpu_tree_verification_sha256'];items=n.load(out);val=[i for i in items if i['split']=='validation'];parent={x['id']:x for x in c.read(H/'runs/native_extension_union_v1/predictions.json')};scores={};assert len(items)==125 and len(val)==19
  for leaves,obj in protocol['score_files'].items():
   assert c.sha(H/obj['path'])==obj['sha256']
   with np.load(H/obj['path'],allow_pickle=False) as z:scores[int(leaves)]={i['id']:z[i['id']].copy() for i in items}
  reference=c.read(H/'runs/native_extension_union_v1/results.json')['validation']['micro']['3'];table=[];raw=[]
  for config in protocol['configs']:
   if (H/'STOP').exists():raise InterruptedError('STOPbetweencomplementconfigs')
   rows=combine(val,parent,scores[config['max_leaf_nodes']],config['threshold']);result=c.metric(rows,'complementary_union');m=result['micro']['3'];assert m['tp']>=reference['tp'];good=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12;table.append({**config,'micro':result['micro'],'added':sum(len(x['added_tree_predictions']) for x in rows),'feasible':good});raw.append({'config':config,'rows':rows})
  dump(out/'validation_candidates.json',table);dump(out/'validation_predictions.json',raw);good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],-x['max_leaf_nodes'],x['threshold'])) if good else None;dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'reference_linear_native_validation':reference,'table_sha256':c.sha(out/'validation_candidates.json'),'eight_family_config_evaluations':120,'historical4_optimized':False})
  rows=combine(items,parent,scores[selected['max_leaf_nodes']],selected['threshold']) if selected else [];results={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'complementary_union') for scope in ('all_development','train','validation')} if selected else {};dump(out/'predictions.json',rows);dump(out/'results.json',results);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','selected':selected,'feasible':len(good),'new_config_evaluations':15,'eight_family_config_evaluations':120,'new_fit':False,'new_model_predict':False,'historical4_loaded':False,'promotion_allowed':False,'paid_calls':0})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'cpu_tree_complement_verifying','state':'VERIFYING','run_id':a.run,'current_action':'기존선형native예측보존+CPUscore결합15설정완료·독립검산중','progress':{'completed':15,'total':15,'unit':'사전설정'},'latest_result':{'selected':selected,'feasible':len(good),'eight_family_config_evaluations':120,'new_fit':False,'paid_calls':0},'evidence_paths':['cpu_tree_complement_freeze.json',f'runs/{a.run}/selection_freeze.json'],'next_action':'보호예측/추가거리/매칭/범위검산·실패성공모두MR보존','limitations':['AI의사라벨탐색','반복개발검증19','운영교체0']});print(__import__('json').dumps({'selected':selected,'feasible':len(good),'metrics':{k:v['micro']['3'] for k,v in results.items()}},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
