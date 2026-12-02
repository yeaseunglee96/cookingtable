"""Finite persistence question: filter only the already selected18D additions."""
from pathlib import Path
import argparse,subprocess,traceback
import numpy as np
import compare as c
import linear_union as u
H=c.H;R=c.R;dump=u.dump
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Do isolated18D score spikes cause avoidable extra candidates: can minimum-neighborhood-score persistence filter prior additions while maintaining its validationP/R and strictly improvingF1?',
 'motivation':'1170D family failed; train-only qualitative observations include repeated movements and local activity changes. Neither proves a persistence gate will help; brief genuine boundaries may be lost.',
 'rule':'Freeze selected18D lambda.01/peakthreshold.65 and every resulting added candidate. Keep every originalMobile prediction. Retain an old added candidate only if min(raw18Dscore[i-k:i+k+1])>=gate threshold. No re-peaking/NMS/newcandidates/deletionofMobile.',
 'configs':[{'radius':k,'gate_threshold':t} for k in (1,2,3) for t in (.2,.35,.5,.65,.8)],
 'selection':'validation19 common support only;P>=selected18DunionP,R>=itsR,F1>itsF1;highestF1,lowerFP,feweradded,largerradius,highergatethreshold. None feasible=>no new selected gate; preserve prior research policy and operatingMobile.',
 'support':'Same common i-11..i+8. Parent18D own support i-4..i+3 plus radius<=3 fits i-7..i+6 inside common; full-valid/closed guard thus still applies. Boundary support/sample/reference counts unchanged; point-valid refs remainFN denominator;1/3/5s one-to-one max matching.',
 'scope':'Initial125/96originals;train106descriptiveafterselection,validation19onlychoice;historical4 feature/target/score/selection/evalexcluded,sharedguardJSONparsedwhole;officialfinal6unknown;unreviewedAIonly.',
 'budget':'15fixed policies,zero newoptimizer/encoder/decode/download/API/paid/environment/server;STOPbetweenpolicies,do not widen after outcomes.',
 'exposure':'fourth family adds15 to three-family45=60 policies for these4families only; repeatedvalidation19,not independent evaluation or whole-project count.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'linear_union.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
 'parent_predictions_sha256':c.sha(H/'runs/linear_union_v1/predictions.json'),'parent_results_sha256':c.sha(H/'runs/linear_union_v1/results.json'),'score_file_sha256':c.sha(H/'runs/short_linear_v1/l2_0p01_scores.npz'),'baseline_sha256':c.sha(H/'runs/frozen_compare_v2/predictions.json'),'paid_calls':0,'promotion_allowed':False}
def gate(items,parent,scores,k,threshold):
 rows=[]
 for i in items:
  p=parent[i['id']];assert i['baseline_predictions']==p['baseline_predictions'];extra=[]
  for at in p['added_predictions']:
   found=np.flatnonzero(i['times']==at);assert len(found)==1;j=int(found[0]);assert i['mask'][j] and j>=11 and j+8<len(i['times'])
   if float(np.min(scores[i['id']][j-k:j+k+1]))>=threshold:extra.append(at)
  rows.append({**{key:p[key] for key in ['id','original','split','references','short','eligible_samples','baseline_predictions']},'parent_added_predictions':p['added_predictions'],'added_predictions':extra,'predictions':{'gated_union':sorted(p['baseline_predictions']+extra)}})
 return rows
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='temporal_gate_union_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'temporal_gate_union_freeze.json';assert not p.exists();dump(p,design());print('TEMPORAL_GATE_FROZEN_NO_EVAL');return
 assert a.code_commit;protocol=c.read(H/'temporal_gate_union_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'code_commit':a.code_commit,'source_blob_matches':True})
 try:
  assert c.sha(H/'runs/linear_union_v1/predictions.json')==protocol['parent_predictions_sha256'] and c.sha(H/'runs/linear_union_v1/results.json')==protocol['parent_results_sha256'] and c.sha(H/'runs/short_linear_v1/l2_0p01_scores.npz')==protocol['score_file_sha256']
  items=u.load(out);val=[i for i in items if i['split']=='validation'];parent={p['id']:p for p in c.read(H/'runs/linear_union_v1/predictions.json')};assert len(items)==125 and len(val)==19 and set(parent)=={i['id'] for i in items}
  with np.load(H/'runs/short_linear_v1/l2_0p01_scores.npz',allow_pickle=False) as z:scores={i['id']:z[i['id']].copy() for i in items}
  reference=c.read(H/'runs/linear_union_v1/results.json')['validation']['micro']['3'];table=[];raw=[]
  for config in protocol['configs']:
   if (H/'STOP').exists():raise InterruptedError('STOPbetweengates')
   rows=gate(val,parent,scores,config['radius'],config['gate_threshold']);result=c.metric(rows,'gated_union');m=result['micro']['3'];feasible=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12
   table.append({**config,'micro':result['micro'],'added':sum(len(x['added_predictions']) for x in rows),'feasible':feasible});raw.append({'config':config,'rows':rows})
  dump(out/'validation_candidates.json',table);dump(out/'validation_predictions.json',raw);good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['radius'],x['gate_threshold'])) if good else None
  dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'reference18D_union_validation':reference,'validation_table_sha256':c.sha(out/'validation_candidates.json'),'four_family_policy_count':60,'historical4_optimized':False})
  rows=gate(items,parent,scores,selected['radius'],selected['gate_threshold']) if selected else [];result={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'gated_union') for scope in ('all_development','train','validation')} if selected else {}
  dump(out/'predictions.json',rows);dump(out/'results.json',result);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','selected':selected,'feasible':len(good),'new_policies':15,'four_family_policy_count':60,'new_training':False,'historical4_loaded':False,'human_flags_changed':False,'promotion_allowed':False,'paid_calls':0})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'temporal_gate_verifying','state':'VERIFYING','run_id':a.run,'current_action':'기존18D추가후보만거르는지속성15정책완료,독립검산중','progress':{'completed':15,'total':15,'unit':'사전정책'},'latest_result':{'selected':selected,'feasible':len(good),'four_family_policy_count':60,'paid_calls':0},'evidence_paths':['temporal_gate_union_freeze.json',f'runs/{a.run}/selection_freeze.json'],'next_action':'마스크/후보부분집합/지속성/매칭검산·MR동기화','limitations':['미검수AI참조','반복개발검증19','운영교체0']})
  print(__import__('json').dumps({'selected':selected,'feasible':len(good),'metrics':{k:v['micro']['3'] for k,v in result.items()}},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
