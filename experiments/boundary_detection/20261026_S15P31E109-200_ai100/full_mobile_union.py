"""Finite1170D frozen-feature complementarity study; separate from completed runs."""
import argparse,subprocess,time,traceback,hashlib
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
import compare as c
import short_linear as s
import linear_union as u
H=c.H;R=c.R;dump=u.dump

def design():
 sources=[Path(__file__),H/'short_linear.py',H/'linear_union.py',H/'compare.py',c.CONTEXT/'run.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Does keeping frozen Mobile576D direction plus its absolute temporal difference improve complementarity over the selected18D union, using the same loss rows and baseline-preservation rule?',
 'motivation':'Train-only12case observations show both repeated motion and local object/activity changes; they motivate a feature hypothesis but do not establish semantic truth or causal success.',
 'features':'1170D = parent18D + unit-normalized cached Mobile576D at i + abs(e[i]-e[i-1])576D; unchanged encoder cache, no new decode. Native raw-frame support remains i-4..i+3, common i-11..i+8.',
 'training':{'assigned_clips':106,'assigned_originals':77,'actual_loss_clips':88,'actual_loss_originals':71,'actual_rows':38374,'steps':600,'seed':200,'optimizer':'Adam','learning_rate':.03,'initialization':'all weights/bias zero','normalization':'same eligible train native-support rows only, float64 population mean/std castFP32, floor1e-6,clip[-10,10]','targets':'same parent triangular1sec targets; same positive_weight cap20','loss':'weighted BCE mean +lambda*sum(weight^2)/18; bias unregularized; same per-coordinate coefficient as parent18D mean penalty, not dimension-diluted','parameters':1171,'l2':[.001,.01,.1]},
 'thresholds':[.2,.35,.5,.65,.8],'selection':'15validation19 common-support union policies only. Require P>=previous selected18D unionP AND R>=itsR AND F1>itsF1. Choose highestF1,lowerFP,feweradded,strongerL2,higherthreshold. None feasible =>no selected1170D model; preserve prior research policy and operating Mobile baseline.',
 'union_rule':'Keep every frozen Mobile prediction; add local maxima/NMS3 new-score peaks only farther than3sec from every Mobile prediction. Same common support and all5008 point-valid refs inFN denominator.',
 'exposure':'third family adds15 policies to previous two families30 =45 total for these3families only; repeated development validation19,not independent evaluation or whole-project search count; all125 descriptive after selectionfreeze.',
 'scope':'125development/96originals only, train106 validation19; historical4 excluded from feature/target/score/normalization/fitting/selection/evaluation; shared supervision JSON parsed whole but historical4 not assembled; officialfinal6 registry unknown.',
 'budget':'3models*600fullbatchFP32 updates,max120s/model,15policies,localRTX4050; no encoder/decode/download/API/paid/newserver/environment change; no widening after results; STOP between models and descriptors.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in sources},'feature_manifest_sha256':c.sha(H/'runs/feature_verification_v1/feature_manifest.json'),'allocation_sha256':c.sha(H/'runs/allocation_v2/allocation.json'),'parent18_training_receipts_sha256':c.sha(H/'runs/short_linear_v1/training_receipts.json'),'parent18_union_results_sha256':c.sha(H/'runs/linear_union_v1/results.json'),'parent18_union_selection_sha256':c.sha(H/'runs/linear_union_v1/selection_freeze.json'),'baseline_predictions_sha256':c.sha(H/'runs/frozen_compare_v2/predictions.json'),'paid_calls':0,'promotion_allowed':False}

def load(out):
 items=s.load(out,c.read(H/'short_linear_freeze.json'));fm={x['id']:x for x in c.read(H/'runs/feature_verification_v1/feature_manifest.json')};receipts=[]
 parent=c.read(H/'runs/short_linear_v1/input_receipts.json');assert {i['id'] for i in items}=={x['id'] for x in parent}
 for i in items:
  if (H/'STOP').exists():raise InterruptedError('STOP duringfullfeatures')
  fp=R/fm[i['id']]['path'];assert c.sha(fp)==fm[i['id']]['sha256']
  with np.load(fp,allow_pickle=False) as z:e=z['embedding'].copy()
  e=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
  i['features']=np.column_stack([i['features'],e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]]).astype(np.float32)
  assert i['features'].shape==(len(i['times']),1170) and np.isfinite(i['features']).all()
  receipts.append({'id':i['id'],'original':i['original'],'split':i['split'],'shape':list(i['features'].shape),'descriptor_sha256':hashlib.sha256(i['features'].tobytes()).hexdigest(),'target_sha256':hashlib.sha256(i['targets'].tobytes()).hexdigest(),'native_mask_sha256':hashlib.sha256(i['masks']['native'].tobytes()).hexdigest(),'common_mask_sha256':hashlib.sha256(i['masks']['common'].tobytes()).hexdigest(),'feature_sha256':fm[i['id']]['sha256']})
 dump(out/'full_feature_receipts.json',receipts);return items

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='full_mobile_union_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'full_mobile_union_freeze.json';assert not p.exists();dump(p,design());print('FULL_MOBILE_UNION_FROZEN_NO_FIT');return
 assert a.code_commit;protocol=c.read(H/'full_mobile_union_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True})
 try:
  torch.set_num_threads(4);torch.manual_seed(200);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;assert torch.cuda.is_available()
  items=load(out);fit=[i for i in items if i['split']=='train'];val=[i for i in items if i['split']=='validation'];active=[i for i in fit if i['masks']['native'].any()]
  assert len(fit)==106 and len(val)==19 and len(active)==88 and len({i['original'] for i in active})==71
  x=np.concatenate([i['features'][i['masks']['native']] for i in fit]);y=np.concatenate([i['targets'][i['masks']['native']] for i in fit]);assert x.shape==(38374,1170)
  mean=x.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(x.astype(np.float64).std(0),1e-6).astype(np.float32)
  parent=c.read(H/'runs/short_linear_v1/prefit_counts.json');assert np.array_equal(mean[:18],np.asarray(parent['normalization_mean'],np.float32)) and np.array_equal(std[:18],np.asarray(parent['normalization_std'],np.float32)) and float(y.sum())==parent['fit_target_mass']
  tx=torch.from_numpy(np.clip((x-mean)/std,-10,10)).cuda();ty=torch.from_numpy(y).cuda();pw=min(20.,float((len(y)-y.sum())/y.sum()));pos=torch.tensor(pw,device='cuda')
  dump(out/'prefit_counts.json',{'at':c.now(),'assigned_clips':106,'assigned_originals':77,'actual_loss_clips':88,'actual_loss_originals':71,'fit_rows':len(x),'fit_target_mass':float(y.sum()),'positive_weight':pw,'normalization_mean':mean.tolist(),'normalization_std':std.tolist(),'zero_loss_ids':[i['id'] for i in fit if not i['masks']['native'].any()],'historical4_loaded':False,'parent18_normalization_exact':True})
  baseline=u.load(out);vbase=[i for i in baseline if i['split']=='validation'];assert {i['id'] for i in vbase}=={i['id'] for i in val}
  reference=c.read(H/'runs/linear_union_v1/results.json')['validation']['micro']['3'];training=[];choices=[];all_scores={};validation_rows=[]
  for reg in protocol['training']['l2']:
   if (H/'STOP').exists():raise InterruptedError('STOPbetweenmodels')
   model=nn.Linear(1170,1).cuda();nn.init.zeros_(model.weight);nn.init.zeros_(model.bias);opt=torch.optim.Adam(model.parameters(),lr=.03);log=[];torch.cuda.reset_peak_memory_stats();torch.cuda.synchronize();start=time.perf_counter()
   for step in range(600):
    opt.zero_grad(set_to_none=True);bce=F.binary_cross_entropy_with_logits(model(tx).squeeze(1),ty,pos_weight=pos);loss=bce+reg*model.weight.square().sum()/18;loss.backward();opt.step()
    if step%100==0 or step==599:log.append({'step':step+1,'loss':float(loss.detach()),'bce':float(bce.detach())})
    if time.perf_counter()-start>120:raise TimeoutError('120s/model budget exceeded')
   torch.cuda.synchronize();elapsed=time.perf_counter()-start;name='l2_'+str(reg).replace('.','p');path=out/'models'/(name+'.pt');path.parent.mkdir(exist_ok=True)
   torch.save({'state_dict':model.cpu().state_dict(),'mean':mean,'std':std,'lambda':reg,'steps':600,'positive_weight':pw,'dimensions':1170,'penalty_denominator':18},path);model.cuda().eval();scores={}
   with torch.inference_mode():
    for i in items:scores[i['id']]=torch.sigmoid(model(torch.from_numpy(np.clip((i['features']-mean)/std,-10,10)).cuda()).squeeze(1)).cpu().numpy()
   all_scores[reg]=scores;np.savez_compressed(out/(name+'_scores.npz'),**scores);training.append({'lambda':reg,'fit_s':elapsed,'steps':600,'loss':log,'model_sha256':c.sha(path),'peak_torch_allocated_bytes':torch.cuda.max_memory_allocated()})
   for threshold in protocol['thresholds']:
    rows=u.combine(vbase,scores,threshold);result=c.metric(rows,'union');m=result['micro']['3'];feasible=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12
    choice={'lambda':reg,'threshold':threshold,'micro':result['micro'],'added':sum(len(i['added_predictions']) for i in rows),'feasible':feasible};choices.append(choice);validation_rows.append({'config':{'lambda':reg,'threshold':threshold},'rows':rows})
   dump(out/'training_receipts.json',training);dump(out/'validation_candidates.json',choices)
   dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'full_mobile_union_training','state':'TRAINING','run_id':a.run,'current_action':f'1170차원 선형분류기 {len(training)}/3 학습·검증완료','progress':{'completed':len(training),'total':3,'unit':'고정L2모델'},'latest_result':{'actual_loss_clips':88,'actual_loss_originals':71,'rows':38374,'paid_calls':0},'evidence_paths':['full_mobile_union_freeze.json',f'runs/{a.run}/training_receipts.json'],'next_action':'사전15정책만 선택·검산·MR갱신','limitations':['미검수AI참조','반복개발검증19','운영교체0']})
  dump(out/'validation_predictions.json',validation_rows);good=[v for v in choices if v['feasible']];selected=max(good,key=lambda z:(z['micro']['3']['f1'],-z['micro']['3']['fp'],-z['added'],z['lambda'],z['threshold'])) if good else None
  dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'reference18D_union_validation':reference,'candidate_table_sha256':c.sha(out/'validation_candidates.json'),'historical4_optimized':False,'new_policy_count':15,'three_family_development_policy_count':45})
  rows=u.combine(baseline,all_scores[selected['lambda']],selected['threshold']) if selected else [];results={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'union') for scope in ('all_development','train','validation')} if selected else {}
  dump(out/'predictions.json',rows);dump(out/'results.json',results);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','selected':selected,'feasible':len(good),'models':3,'new_policies':15,'cumulative_three_families':45,'historical4_loaded':False,'promotion_allowed':False,'paid_calls':0})
  print(__import__('json').dumps({'selected':selected,'feasible':len(good),'metrics':{k:v['micro']['3'] for k,v in results.items()}},indent=2))
 except BaseException:
  dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
