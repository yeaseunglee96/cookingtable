"""One frozen innercandidate fulltrainCPUrefit and one exposedvalidation19 audit."""
from pathlib import Path
import argparse,subprocess,time,traceback
import numpy as np,torch
import compare as c
import short_linear as s
import train_inner_oof as inner
H=c.H;R=c.R;dump=s.dump
def design():
 chosen=c.read(H/'runs/train_inner_oof_v1/inner_selection_freeze.json')['inner_candidate'];assert chosen['model']=='linear_0p01' and chosen['threshold']==.5
 return {'at':c.now(),'jira':'S15P31E109-200','purpose':'Singleaudit of candidate fixed by groupedtrainOOF;no newvalidationgrid or post-audit threshold search.',
 'candidate':{'kind':'linear18D','lambda':.01,'threshold':.5,'NMS_s':3,'seed':200,'steps':600,'optimizer':'CPUAdam','lr':.03,'support':'native i-4..i+3','pipeline':'puremodelpeaks,notmixingoldprotectedpredictions'},
 'refit':'allassignedtrain106/77originals;actualnative88/71,38374rows,targetmass3207;mean/std/posweighttrainonly;4CPUthreads,45ssoftmodel/600stotal checks from frozeninnerhelper.',
 'audit':'Onevalidation19/19originals581refs policy only after source/protocolfreeze;all125/96originals5008refs descriptive train+validation;historical4 excluded. Compare candidateP/R>=currentCPU-complementreferenceP/R andstrictFgain at3s. No parameter changes or extra policy after auditfailure;operatingMobile unchanged.',
 'comparison_role':'purecandidate vs existingmixedresearchpolicy is pipeline comparison,not isolatedarchitectureablation. Same native coverage/AI100criterion.',
 'exposure':{'prior_outer_configs':120,'this_outer_policy':1,'new_outer_total':121,'prior_inner_configs':30,'independence':'validation19alreadyrepeatedlyexposed;oneauditdoesnotmakeitfreshholdout;innerOOFwasusedforselection'},
 'label_policy':'AI100userauthorized;provenance/reviewstate notqualitygrade orautomaticweight;flags/partitions unchanged,positiveclassweight fromtraintargetmass only;officialfinal6unknown.',
 'budget':'one600stepCPUmodel,onevalidationthreshold;noencoder/decode/newGPU/API/paid/cloud/server/environment;STOPchecks;no widenedthresholdsearch.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'train_inner_oof.py',H/'short_linear.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
 'inner_selection_sha256':c.sha(H/'runs/train_inner_oof_v1/inner_selection_freeze.json'),'inner_verification_sha256':c.sha(H/'runs/train_inner_oof_verification_v1/verification.json'),'reference_results_sha256':c.sha(H/'runs/cpu_tree_complement_v1/results.json'),'feature18_sha256':c.sha(H/'runs/short_linear_v1/descriptors18.npz'),'allocation_sha256':c.sha(H/'runs/allocation_v2/allocation.json'),'paid_calls':0,'operational_adoption':False}
def load_validation(out):
 alloc=[x for x in c.read(H/'runs/allocation_v2/allocation.json') if x['allocation']=='validation'];fm={x['id']:x for x in c.read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in c.read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items=[];receipts=[]
 with np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as z:
  for a in alloc:
   id=a['clip_sha256'];assert c.sha(R/fm[id]['path'])==fm[id]['sha256'] and c.sha(R/a['project_path'])==a['project_sha256'];p=c.read(R/a['project_path']);g=guards[id];assert all(x['reviewed'] is False for x in p['segments']);meta={'duration_s':a['duration_s'],'segments':p['segments'],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s'],'boundary_times_s':[x['at_s'] for x in g['boundary_candidates']]}
   with np.load(R/fm[id]['path'],allow_pickle=False) as raw:t=raw['timestamps_s'].copy();support=raw['support_intervals_s'].copy();valid=raw['difference_valid'].copy()
   mask=s.native_mask(t,support,valid,meta);refs=c.NS['eligible_boundaries'](meta).tolist();items.append({'id':id,'original':a['original_sha256'],'split':'validation','times':t,'x':z[id].copy(),'mask':mask,'references':refs,'short':c.NS['short_boundaries'](meta)});receipts.append({'id':id,'original':a['original_sha256'],'feature_sha256':fm[id]['sha256'],'eligible_samples':int(mask.sum()),'references':len(refs)})
 assert len(items)==19 and sum(len(i['references']) for i in items)==581;dump(out/'validation_input_receipts.json',receipts);return items
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='train_inner_single_audit_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'train_inner_single_audit_freeze.json';assert not p.exists();dump(p,design());print('SINGLE_AUDIT_FROZEN_NO_FIT_OR_AUDIT');return
 assert a.code_commit;protocol=c.read(H/'train_inner_single_audit_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes();assert c.sha(H/'runs/train_inner_oof_v1/inner_selection_freeze.json')==protocol['inner_selection_sha256'] and c.sha(H/'runs/cpu_tree_complement_v1/results.json')==protocol['reference_results_sha256'] and c.sha(H/'runs/short_linear_v1/descriptors18.npz')==protocol['feature18_sha256']
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True});start=time.perf_counter()
 try:
  torch.set_num_threads(4);assert not torch.cuda.is_initialized();train=[{**i,'split':'train'} for i in inner.load_train(out)];val=load_validation(out);assert not {i['original'] for i in train}&{i['original'] for i in val};folder=out/'models';folder.mkdir();name,vscores,receipt=inner.fit_linear(train,val,.01,folder,start);dump(out/'refit_receipt.json',receipt);ck=torch.load(R/receipt['model_path'],map_location='cpu',weights_only=False);model=torch.nn.Linear(18,1).eval();model.load_state_dict(ck['state_dict']);scores=dict(vscores)
  with torch.inference_mode():
   for i in train:scores[i['id']]=torch.sigmoid(model(torch.from_numpy(np.clip((i['x']-ck['mean'])/ck['std'],-10,10))).squeeze(1)).numpy()
  items=train+val;np.savez_compressed(out/'fixed_candidate_scores.npz',**scores);rows=inner.predict_rows(items,scores,.5);results={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'candidate') for scope in ('all_development','train','validation')};reference=c.read(H/'runs/cpu_tree_complement_v1/results.json')['validation']['micro']['3'];m=results['validation']['micro']['3'];passes=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12
  dump(out/'predictions.json',rows);dump(out/'results.json',results);dump(out/'audit_decision.json',{'at':c.now(),'fixed_candidate':protocol['candidate'],'candidate_validation':m,'reference_validation':reference,'meets_prespecified_reference_gate':passes,'thresholds_evaluated':[.5],'no_reselection':True,'operational_adoption':False});assert not torch.cuda.is_initialized();dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','CPU_refit_models':1,'outer_policies_evaluated':1,'prior_outer_configs':120,'outer_total':121,'prior_inner_configs':30,'meets_reference_gate':passes,'clips':125,'originals':96,'validation_refs':581,'all_development_refs':5008,'GPU_initialized':False,'historical4_loaded':False,'wall_s':time.perf_counter()-start,'paid_calls':0,'operational_adoption':False})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'train_inner_single_audit_verifying','state':'VERIFYING','run_id':a.run,'current_action':'내부고정선형후보1개CPUrefit·검증19단일audit완료·재선택0','progress':{'completed':1,'total':1,'unit':'동결audit정책'},'latest_result':{'meets_reference_gate':passes,'outer_total':121,'prior_inner_configs':30,'paid_calls':0},'evidence_paths':['train_inner_single_audit_freeze.json',f'runs/{a.run}/audit_decision.json'],'next_action':'train정규화/재생/매칭/단일설정검산후성공실패공유','limitations':['이미노출한검증19','OOF선택이력유지','라벨출처는품질등급아님','운영교체0']});print(__import__('json').dumps({'candidate_validation':m,'meets_reference_gate':passes,'outer_total':121,'metrics':{k:v['micro']['3'] for k,v in results.items()}},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
