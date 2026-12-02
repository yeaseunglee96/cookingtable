"""Finite train-only18D logistic study; historical4 never loaded or selected on."""
import argparse,json,time,traceback,subprocess
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
import compare as c
H=c.H;R=c.R
def dump(p,x):
 for attempt in range(40):
  try:return c.dump(p,x)
  except PermissionError:
   if attempt==39:raise
   time.sleep(min(.025*(attempt+1),.5))
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','hypothesis':'A small regularized classifier over frozen2s appearance/difference contrasts can improve fixed MobileNet verifier on the same common support, without high-capacity overfit.',
  'method':'18D = difference magnitude+its derivative (2),before/after2s spatial-difference contrasts (8),before/after2s normalized-MobileNet contrasts (8). No frozen TCN score input; fixed encoder cache only.',
  'feature_columns':[2,3,*range(4,12),*range(28,36)],'model':'single18-to1 linear sigmoid,19parameters','l2':[.001,.01,.1],'thresholds':[.2,.35,.5,.65,.8],
  'training':{'split':'train106clips/77originals only','steps':600,'optimizer':'Adam','learning_rate':.03,'seed':200,'batch':'full eligible train samples, no shuffle','targets':'maximum triangular max(0,1-|t-ref|/1s) over point-eligible AI refs','positive_weight':'min(20,(N-sum(y))/sum(y)) on eligible train targets only','normalization':'mean/std from eligible train native-support rows only;std>=1e-6;clip[-10,10]','loss':'weighted BCEWithLogits mean +lambda*mean(weight^2);bias unregularized'},
  'selection':'validation19/19 only, common support only,15configs; feasible P>=frozen Mobile validationP AND R>=frozen Mobile validationR, then highestF1,lowerFP,strongerL2,higherthreshold; baseline fallback if none feasible. No selection from all125,train,historical4,native sensitivity.',
  'primary':'same common support i-11..i+8 as frozen125,all5008 point-valid refs remainFN denominator,1/3/5s maximum-cardinality matching,NMS3',
  'native_sensitivity':'new model own conservative raw-frame support i-4..i+3,including neighboring local maxima; separate opportunity/coverage effect, not a pure classifier/architecture improvement; never used for selection',
  'scope':'125development clips/96originals only,already exposed AI reference development; historical4 excluded from every loader; official final6 registry unknown,no final/generalization claim',
  'sources':[{'title':'Rethinking Few-Shot Image Classification: a Good Embedding Is All You Need?','authors':'Yonglong Tian,Yue Wang,Dilip Krishnan,Joshua B.Tenenbaum,Phillip Isola','year':2020,'url':'https://arxiv.org/html/2003.11539v2','read_scope':'abstract,introduction,sections3.1/3.2; frozen representation plus regularized linear classifier motivation','distinction':'not few-shot reproduction; our temporal18D AI-boundary task,existing ImageNet MobileNet encoder,no self-distillation'}],
  'budget':'one fixed18D family,3L2 x600 fullbatch updates,15validation policies,max120s/model;localCUDA FP32/no TF32;no new encoder/decode/download/API/paid/server changes;STOP between clips/models;no widening after results',
  'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'compare.py',c.CONTEXT/'run.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
  'feature_manifest_sha256':c.sha(H/'runs/feature_verification_v1/feature_manifest.json'),'allocation_sha256':c.sha(H/'runs/allocation_v2/allocation.json'),'baseline125_results_sha256':c.sha(H/'runs/frozen_compare_v2/results.json'),'reference_status':'unreviewed_ai_only','paid_calls':0,'promotion_allowed':False}
def native_mask(t,s,v,meta):
 point=c.NS['interval_mask'](s,meta)&v;i=np.arange(len(t));a=np.maximum(0,i-4);b=np.minimum(len(t)-1,i+3);bad=np.r_[0,np.cumsum(~v)]
 return point&c.NS['interval_mask'](np.column_stack([t[a],t[b]]),meta)&(i>=4)&(i+3<len(t))&((bad[b+1]-bad[a])==0)
def load(out,protocol):
 allrows=c.read(H/'runs/allocation_v2/allocation.json');selected=[x for x in allrows if x['allocation']!='test'];assert len(selected)==125
 guards={x['clip_sha256']:x for x in c.read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};fm={x['id']:x for x in c.read(H/'runs/feature_verification_v1/feature_manifest.json')};items=[];receipts=[]
 for k,x in enumerate(selected):
  if (H/'STOP').exists():raise InterruptedError('STOP during descriptors')
  id=x['clip_sha256'];fp=R/fm[id]['path'];assert c.sha(fp)==fm[id]['sha256']
  assert c.sha(R/x['project_path'])==x['project_sha256'];p=c.read(R/x['project_path']);assert all(s['reviewed'] is False for s in p['segments'])
  g=guards[id];meta={'duration_s':x['duration_s'],'segments':p['segments'],'boundary_times_s':[b['at_s'] for b in g['boundary_candidates']],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s']}
  with np.load(fp,allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy();diff=z['difference'].copy();e=z['embedding'].copy()
  d=np.column_stack([diff,v]).astype(np.float32);dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
  e=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8);item={'id':id,'times':t,'features':{'difference':dx,'embedding':np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])}}
  features=c.NS['descriptors'](item,np.zeros(len(t),np.float32),'embedding')[:,protocol['feature_columns']];assert features.shape==(len(t),18) and np.isfinite(features).all()
  refs=c.NS['eligible_boundaries'](meta).tolist();target=np.zeros(len(t),np.float32)
  for r in refs:target=np.maximum(target,np.maximum(0,1-np.abs(t-r)).astype(np.float32))
  masks={'common':c.mask_for(t,s,v,meta,True),'native':native_mask(t,s,v,meta)}
  assert np.all(~masks['common']|masks['native'])
  items.append({'id':id,'original':x['original_sha256'],'split':x['allocation'],'times':t,'features':features,'targets':target,'masks':masks,'references':refs,'short':c.NS['short_boundaries'](meta)})
  receipts.append({'id':id,'original_sha256':x['original_sha256'],'split':x['allocation'],'samples':len(t),'feature_sha256':fm[id]['sha256'],'descriptor_sha256':__import__('hashlib').sha256(features.tobytes()).hexdigest(),'eligible_common':int(masks['common'].sum()),'eligible_native':int(masks['native'].sum()),'references':len(refs)})
 dump(out/'input_receipts.json',receipts);np.savez_compressed(out/'descriptors18.npz',**{i['id']:i['features'] for i in items})
 return items
def scored_rows(items,scores,threshold,mask):
 return [{'id':i['id'],'original':i['original'],'split':i['split'],'references':i['references'],'short':i['short'],'eligible_samples':int(i['masks'][mask].sum()),'predictions':{'candidate':c.NS['peaks'](i['times'],scores[i['id']],i['masks'][mask],threshold,3.)}} for i in items]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--run',default='short_linear_v1');ap.add_argument('--code-commit');a=ap.parse_args()
 if a.freeze_only:
  p=H/'short_linear_freeze.json';assert not p.exists();dump(p,design());print('SHORT_LINEAR_FROZEN_NO_FIT');return
 assert a.code_commit,'Actual prefit source commit required';protocol=c.read(H/'short_linear_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 source=Path(__file__).relative_to(R).as_posix();raw=subprocess.check_output(['git','show',a.code_commit+':'+source],cwd=R);assert raw==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches_worktree':True,'local_shared_HEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),'parent_snapshot':protocol['baseline125_results_sha256']})
 try:
  torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;torch.manual_seed(200);assert torch.cuda.is_available()
  items=load(out,protocol);fit=[i for i in items if i['split']=='train'];val=[i for i in items if i['split']=='validation'];assert len(fit)==106 and len(val)==19
  x=np.concatenate([i['features'][i['masks']['native']] for i in fit]);y=np.concatenate([i['targets'][i['masks']['native']] for i in fit]);assert len(x)>0 and y.sum()>0
  mean=x.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(x.astype(np.float64).std(0),1e-6).astype(np.float32)
  tx=torch.from_numpy(np.clip((x-mean)/std,-10,10)).cuda();ty=torch.from_numpy(y).cuda();pw=min(20.,float((len(y)-y.sum())/y.sum()));pos=torch.tensor(pw,device='cuda')
  dump(out/'prefit_counts.json',{'at':c.now(),'fit_clips':106,'fit_originals':len({i['original'] for i in fit}),'validation_clips':19,'validation_originals':len({i['original'] for i in val}),'fit_rows':len(x),'fit_target_mass':float(y.sum()),'positive_weight':pw,'normalization_mean':mean.tolist(),'normalization_std':std.tolist(),'zero_loss_train_ids':[i['id'] for i in fit if not i['masks']['native'].any()],'historical4_loaded':False})
  baseline=c.read(H/'runs/frozen_compare_v2/results.json')['strict']['validation']['mobile']['micro']['3'];choices=[];all_scores={};training=[]
  for reg in protocol['l2']:
   if (H/'STOP').exists():raise InterruptedError('STOP between models')
   model=nn.Linear(18,1).cuda();nn.init.zeros_(model.weight);nn.init.zeros_(model.bias);opt=torch.optim.Adam(model.parameters(),lr=.03);start=time.perf_counter();losslog=[];torch.cuda.reset_peak_memory_stats()
   for step in range(600):
    opt.zero_grad(set_to_none=True);logits=model(tx).squeeze(1);bce=F.binary_cross_entropy_with_logits(logits,ty,pos_weight=pos);loss=bce+reg*model.weight.square().mean();loss.backward();opt.step()
    if step%100==0 or step==599:losslog.append({'step':step+1,'loss':float(loss.detach()),'bce':float(bce.detach())})
    if time.perf_counter()-start>120:raise TimeoutError('Fixed120s/model budget exceeded')
   torch.cuda.synchronize();elapsed=time.perf_counter()-start;name='l2_'+str(reg).replace('.','p');path=out/'models'/f'{name}.pt';path.parent.mkdir(exist_ok=True)
   torch.save({'state_dict':model.cpu().state_dict(),'mean':mean,'std':std,'lambda':reg,'steps':600,'positive_weight':pw,'feature_columns':protocol['feature_columns']},path);model.cuda().eval();scores={}
   with torch.inference_mode():
    for i in items:scores[i['id']]=torch.sigmoid(model(torch.from_numpy(np.clip((i['features']-mean)/std,-10,10)).cuda()).squeeze(1)).cpu().numpy()
   all_scores[reg]=scores;np.savez_compressed(out/f'{name}_scores.npz',**scores);training.append({'lambda':reg,'steps':600,'fit_s':elapsed,'loss':losslog,'model_sha256':c.sha(path),'peak_torch_allocated_bytes':torch.cuda.max_memory_allocated()})
   for threshold in protocol['thresholds']:
    measured=c.metric(scored_rows(val,scores,threshold,'common'),'candidate');m=measured['micro']['3'];choices.append({'lambda':reg,'threshold':threshold,'validation_micro':measured['micro'],'feasible':m['precision']>=baseline['precision'] and m['recall']>=baseline['recall']})
   dump(out/'training_receipts.json',training);dump(out/'validation_candidates.json',choices)
   dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'short_linear_training','state':'TRAINING','run_id':a.run,'current_action':f'짧은 문맥18차원 분류기 {len(training)}/3개 학습·검증 완료','progress':{'completed':len(training),'total':3,'unit':'고정 L2 모델'},'latest_result':{'historical4_loaded':False,'training_rows':len(x),'paid_calls':0},'evidence_paths':['short_linear_freeze.json',f'runs/{a.run}/prefit_counts.json',f'runs/{a.run}/training_receipts.json'],'next_action':'미리 정한15정책만 검증19에서 선택·기존공통지원과짧은지원별도보고','limitations':['미검수 AI 참조','과거4 최적화 제외','독립최종평가 아님']})
  feasible=[v for v in choices if v['feasible']];selected=max(feasible,key=lambda x:(x['validation_micro']['3']['f1'],-x['validation_micro']['3']['fp'],x['lambda'],x['threshold'])) if feasible else None
  dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'fallback':'frozen MobileNet' if selected is None else None,'baseline_validation':baseline,'policy':'predeclared feasibleP/R thenF1; native/all125/historical4 not used','candidate_table_sha256':c.sha(out/'validation_candidates.json')})
  result={};predictions={}
  if selected:
   for mask in ('common','native'):
    rows=scored_rows(items,all_scores[selected['lambda']],selected['threshold'],mask);predictions[mask]=rows;result[mask]={s:c.metric([r for r in rows if s=='all_development' or r['split']==s],'candidate') for s in ('all_development','train','validation')}
  dump(out/'predictions.json',predictions);dump(out/'results.json',result);dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','fit_models':3,'validation_policies':15,'selected':selected,'baseline_fallback':selected is None,'historical4_loaded':False,'promotion_allowed':False,'code_commit':a.code_commit,'results_sha256':c.sha(out/'results.json')})
  dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'short_linear_verifying','state':'VERIFYING','run_id':a.run,'current_action':'18차원 분류기 유한 학습3개·검증15정책 완료, 독립 검산 중','progress':{'completed':3,'total':3,'unit':'학습 모델'},'latest_result':{'selected':selected,'baseline_fallback':selected is None,'historical4_loaded':False},'evidence_paths':[f'runs/{a.run}/selection_freeze.json',f'runs/{a.run}/completion.json'],'next_action':'train정규화/모델재생/매칭/지원마스크 독립검증 후성공·실패모두보고·MR갱신','limitations':['검증19는개발선택자료','짧은지원감도는지원변경효과포함','운영승격0']})
  print(json.dumps({'selected':selected,'metrics':{m:{s:v['micro']['3'] for s,v in scopes.items()} for m,scopes in result.items()}},indent=2))
 except BaseException:
  dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc(),'historical4_loaded':False});raise
if __name__=='__main__':main()
