"""Separate support-expansion question; do not call this a classifier-only gain."""
from pathlib import Path
import argparse,subprocess,traceback,hashlib
import numpy as np
import compare as c
import short_linear as s
import linear_union as u
H=c.H;R=c.R;dump=u.dump
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Can already trained18D scores outside the old common envelope recover otherwise unobservable references while preserving prior18D common predictions and validation precision?',
 'distinction':'Explicit SUPPORT EXPANSION experiment,not a pure classifier/architecture improvement. Oldcommonmask i-11..i+8 remains a stratum; addedcenters must be native i-4..i+3 AND NOT common. All point-valid refs remain sameFN denominator; never compare as equal-support model quality.',
 'rule':'Preserve ALL previously selected18D common union predictions (includes originalMobile). Obtain rawscore peaks/NMS3 under full native mask,then discard commoncenter peaks,then add only >3sec from every prior common union prediction. No baseline deletion/reweighting.',
 'configs':[{'lambda':r,'threshold':t} for r in (.001,.01,.1) for t in (.2,.35,.5,.65,.8)],
 'selection':'validation19 only;P>=prior18DcommonunionP,R>=itsR,F1>itsF1;highestF1,lowerFP,feweradded,strongerL2,higherthreshold. None feasible=>no selected extension;keep prior research and operatingMobile. Selectionfreeze precedes train/all125descriptive results.',
 'scope':'125development/96originals only,train106/77 assigned (native-loss88/71 was used by frozen parentmodels),validation19/19; historical4 feature/target/score/normalization/selection/evaluation excluded;sharedguardJSONparsedwhole;officialfinal6unknown;AIreviewed:false unchanged.',
 'coverage_reporting':'Report common/native/new-only counts and relaxed3sec opportunity ceilings separately from model quality; record matched added candidates only as AI agreement,not humanGT; parentcommon rawSHA unchanged.',
 'budget':'15fixed reusepolicies;zero optimizer/encoder/decode/download/API/paid/environment/serverchange;STOPbetweenconfig;no native thresholds widened after outcome.',
 'exposure':'fifthfamily15 plus priorfour60=75policies for these5families only;validation19 repeatedly exposed,not independent evaluation or wholeprojectsearchcount.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'short_linear.py',H/'linear_union.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
 'parent_predictions_sha256':c.sha(H/'runs/linear_union_v1/predictions.json'),'parent_results_sha256':c.sha(H/'runs/linear_union_v1/results.json'),'score_files':{str(r):{'path':'runs/short_linear_v1/l2_'+str(r).replace('.','p')+'_scores.npz','sha256':c.sha(H/'runs/short_linear_v1'/('l2_'+str(r).replace('.','p')+'_scores.npz'))} for r in (.001,.01,.1)},'paid_calls':0,'promotion_allowed':False}
def load(out):
 items=u.load(out);allocation={x['clip_sha256']:x for x in c.read(H/'runs/allocation_v2/allocation.json')};fm={x['id']:x for x in c.read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in c.read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};receipts=[]
 parent={x['id']:x for x in c.read(H/'runs/linear_union_v1/predictions.json')}
 for i in items:
  a=allocation[i['id']];assert a['allocation']!='test';p=c.read(R/a['project_path']);assert all(z['reviewed'] is False for z in p['segments']);g=guards[i['id']]
  meta={'duration_s':a['duration_s'],'segments':p['segments'],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s'],'boundary_times_s':[b['at_s'] for b in g['boundary_candidates']]}
  with np.load(R/fm[i['id']]['path'],allow_pickle=False) as z:t=z['timestamps_s'].copy();support=z['support_intervals_s'].copy();valid=z['difference_valid'].copy()
  native=s.native_mask(t,support,valid,meta);assert np.all(~i['mask']|native);i['common_mask']=i.pop('mask');i['native_mask']=native;i['extension_mask']=native&~i['common_mask'];i['parent_predictions']=parent[i['id']]['predictions']['union'];i['parent_added_predictions']=parent[i['id']]['added_predictions']
  receipts.append({'id':i['id'],'split':i['split'],'original':i['original'],'common_samples':int(i['common_mask'].sum()),'native_samples':int(native.sum()),'extension_samples':int(i['extension_mask'].sum()),'common_mask_sha256':hashlib.sha256(i['common_mask'].tobytes()).hexdigest(),'native_mask_sha256':hashlib.sha256(native.tobytes()).hexdigest(),'extension_mask_sha256':hashlib.sha256(i['extension_mask'].tobytes()).hexdigest()})
 dump(out/'support_receipts.json',receipts)
 coverage={}
 for scope in ('all_development','train','validation'):
  subset=[i for i in items if scope=='all_development' or i['split']==scope];refs=sum(len(i['references']) for i in subset);coverage[scope]={'references':refs,'samples':sum(len(i['times']) for i in subset),'masks':{}}
  for mask in ('common_mask','native_mask','extension_mask'):
   matchable=sum(len(c.NS['match_boundaries'](i['times'][i[mask]].tolist(),i['references'],3)) for i in subset)
   coverage[scope]['masks'][mask]={'samples':sum(int(i[mask].sum()) for i in subset),'relaxed3_matchable_references':matchable,'relaxed3_recall_ceiling':matchable/refs}
 dump(out/'support_opportunity.json',coverage);return items
def combine(items,scores,threshold):
 rows=[]
 for i in items:
  peaks=c.NS['peaks'](i['times'],scores[i['id']],i['native_mask'],threshold,3.);added=[]
  for at in peaks:
   j=int(np.flatnonzero(i['times']==at)[0])
   if i['extension_mask'][j] and all(abs(at-b)>3 for b in i['parent_predictions']):added.append(at)
  rows.append({'id':i['id'],'split':i['split'],'original':i['original'],'references':i['references'],'short':i['short'],'eligible_samples':int(i['native_mask'].sum()),'parent_common_predictions':i['parent_predictions'],'baseline_predictions':i['baseline_predictions'],'added_extension_predictions':added,'predictions':{'extended_union':sorted(i['parent_predictions']+added)}})
 return rows
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='native_extension_union_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'native_extension_union_freeze_v2.json';assert not p.exists();dump(p,design());print('NATIVE_EXTENSION_FROZEN_NO_EVAL');return
 assert a.code_commit;protocol=c.read(H/'native_extension_union_freeze_v2.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True})
 try:
  assert c.sha(H/'runs/linear_union_v1/predictions.json')==protocol['parent_predictions_sha256'] and c.sha(H/'runs/linear_union_v1/results.json')==protocol['parent_results_sha256'];items=load(out);val=[i for i in items if i['split']=='validation'];assert len(items)==125 and len(val)==19
  scores={}
  for reg,obj in protocol['score_files'].items():
   assert c.sha(H/obj['path'])==obj['sha256']
   with np.load(H/obj['path'],allow_pickle=False) as z:scores[float(reg)]={i['id']:z[i['id']].copy() for i in items}
  reference=c.read(H/'runs/linear_union_v1/results.json')['validation']['micro']['3'];table=[];raw=[]
  for config in protocol['configs']:
   if (H/'STOP').exists():raise InterruptedError('STOPbetweenextensionconfigs')
   rows=combine(val,scores[config['lambda']],config['threshold']);result=c.metric(rows,'extended_union');m=result['micro']['3'];feasible=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12
   table.append({**config,'micro':result['micro'],'added':sum(len(x['added_extension_predictions']) for x in rows),'feasible':feasible});raw.append({'config':config,'rows':rows})
  dump(out/'validation_candidates.json',table);dump(out/'validation_predictions.json',raw);good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['lambda'],x['threshold'])) if good else None
  dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'reference18D_common_union_validation':reference,'candidate_table_sha256':c.sha(out/'validation_candidates.json'),'five_family_policy_count':75,'support_expansion':True,'historical4_optimized':False})
  rows=combine(items,scores[selected['lambda']],selected['threshold']) if selected else [];results={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'extended_union') for scope in ('all_development','train','validation')} if selected else {}
  dump(out/'predictions.json',rows);dump(out/'results.json',results);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','selected':selected,'feasible':len(good),'new_policies':15,'five_family_policy_count':75,'support_expansion':True,'historical4_loaded':False,'promotion_allowed':False,'paid_calls':0})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'native_extension_verifying','state':'VERIFYING','run_id':a.run,'current_action':'common밖native지원확대15정책완료·분류기단독개선과구분','progress':{'completed':15,'total':15,'unit':'사전정책'},'latest_result':{'selected':selected,'feasible':len(good),'five_family_policy_count':75,'support_expansion':True,'paid_calls':0},'evidence_paths':['native_extension_union_freeze.json',f'runs/{a.run}/selection_freeze.json',f'runs/{a.run}/support_opportunity.json'],'next_action':'지원/부모예측보존/매칭검산·효과분리보고·MR갱신','limitations':['미검수AI참조','반복개발검증19','지원확대효과포함','운영교체0']})
  print(__import__('json').dumps({'selected':selected,'feasible':len(good),'metrics':{k:v['micro']['3'] for k,v in results.items()}},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
