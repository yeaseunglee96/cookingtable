"""Train-original grouped CPU OOF selection; no new validation19 arrays/metrics."""
from pathlib import Path
import argparse,subprocess,traceback,time,sys,platform,hashlib
import numpy as np,torch,joblib,sklearn
from torch import nn
from torch.nn import functional as F
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits,threadpool_info
import compare as c
import short_linear as s
H=c.H;R=c.R;dump=s.dump
def fold_plan():
 train=[x for x in c.read(H/'runs/allocation_v2/allocation.json') if x['allocation']=='train'];originals=sorted({x['original_sha256'] for x in train});assert len(train)==106 and len(originals)==77
 groups=[x.tolist() for x in np.array_split(np.random.default_rng(200).permutation(originals),3)];assert list(map(len,groups))==[26,26,25];rows=[]
 for fold,held in enumerate(groups):
  fit=set(originals)-set(held);assert not fit&set(held);rows.append({'fold':fold,'fit_originals':sorted(fit),'held_originals':held,'fit_ids':[x['clip_sha256'] for x in train if x['original_sha256'] in fit],'held_ids':[x['clip_sha256'] for x in train if x['original_sha256'] in held]})
 assert sorted(id for f in rows for id in f['held_ids'])==sorted(x['clip_sha256'] for x in train);return rows
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','purpose':'Separate future model selection from repeatedly exposedvalidation19 by building groupedtrain-onlyOOFscores; does not erase earlier120validationconfig exposures.',
 'folds':fold_plan(),'split':'seed200 permutation ofsorted77trainoriginalOIDs into26/26/25;allclipsfromoneoriginalstaytogether;newlearnerfit excludesheldoriginal;sourcegroup/kitchen independence not established.',
 'features':'unchanged cachedraw18D,bscore/dscore excluded; container includes125arrays but onlytrain106 are decompressed,validation19arrays/targets/scores/metrics not assembled;historical4 excluded. Shared allocation/guard metadata readwhole.',
 'pipeline':'PURE newmodel peaks/NMS3 onnative i-4..i+3; no protected frozencommon/linear predictions because those may have seen heldtrain labels. Thus OOF refers to this newlearner pipeline,not the oldmixedpolicy.',
 'linear':{'l2':[.001,.01,.1],'steps':600,'optimizer':'CPUAdam','lr':.03,'seed':200,'normalization':'foldFIT native rows only mean/std float64->FP32,floor1e-6,clip10','loss':'weightedBCE mean+lambda*mean(weight²),biasfree','positive_weight':'min20,(N-targetmass)/targetmass fromfoldFITonly'},
 'tree':{'max_leaf_nodes':[7,15,31],'iterations':200,'lr':.05,'min_leaf':64,'l2':1.,'early_stopping':False,'warm_start_chunks':20,'sample_weight':'1+(foldfitposweight-1)*y','loss':'weightedMSE,clip0..1;rawfeatures,foldfitbins only'},
 'selection':'30inner settings=3linearL2x5threshold+3treeleavesx5threshold. Pick bestlinear OOF F3,lowerFP,strongerL2,higherthreshold. Tree mustP/R>=bestlinear andFstrictlyhigher;amongfeasibleF,lowerFP,fewerleaves,higherthreshold. None=>bestlinear innercandidate. Candidate is for future separately frozenaudit/refit,not operationaladoption.',
 'thresholds':[.2,.35,.5,.65,.8],'references':'Allpoint-validtrain4427remainFN denominator;nativeeligible train38374;OOFselection usesheldscore once/item/config;not unbiasedfinal evaluation because theseOOFmetrics selecthyperparameters.',
 'budgets':'18CPUmodels=3foldsx(3linear+3tree),4threads,soft45s/model checked100linearsteps/20treechunks;soft600s total betweenmodels;STOPbetweenmodels/chunks;no newvalidation19 metrics,encoder/decode/API/paid/server/environment.',
 'outer_exposure':'prior8families120config evaluations remain recorded;thisrun adds0validation19configs. InnerOOF30counts separate,not a fresh independent outerholdout;previous adaptive choices remainknown.',
 'input_authorization':'AI100pseudo-label fit/eval explicitlyuserauthorized;AIprovenance/reviewed:false preserved;not humanGT;officialfinal6unknown.',
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'short_linear.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},'feature18_sha256':c.sha(H/'runs/short_linear_v1/descriptors18.npz'),'allocation_sha256':c.sha(H/'runs/allocation_v2/allocation.json'),'authorization_sha256':c.sha(H/'ai100_explicit_fit_authorization_addendum.json'),'paid_calls':0,'promotion_allowed':False}
def load_train(out):
 selected=[x for x in c.read(H/'runs/allocation_v2/allocation.json') if x['allocation']=='train'];guards={x['clip_sha256']:x for x in c.read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};fm={x['id']:x for x in c.read(H/'runs/feature_verification_v1/feature_manifest.json')};items=[];receipt=[]
 with np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as z:
  for a in selected:
   id=a['clip_sha256'];assert c.sha(R/fm[id]['path'])==fm[id]['sha256'] and c.sha(R/a['project_path'])==a['project_sha256'];project=c.read(R/a['project_path']);assert all(x['reviewed'] is False for x in project['segments']);g=guards[id];meta={'duration_s':a['duration_s'],'segments':project['segments'],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s'],'boundary_times_s':[x['at_s'] for x in g['boundary_candidates']]}
   with np.load(R/fm[id]['path'],allow_pickle=False) as raw:t=raw['timestamps_s'].copy();support=raw['support_intervals_s'].copy();valid=raw['difference_valid'].copy()
   x=z[id].copy();refs=c.NS['eligible_boundaries'](meta).tolist();mask=s.native_mask(t,support,valid,meta);y=np.zeros(len(t),np.float32)
   for r in refs:y=np.maximum(y,np.maximum(0,1-np.abs(t-r)).astype(np.float32))
   assert x.shape==(len(t),18) and np.isfinite(x).all();items.append({'id':id,'original':a['original_sha256'],'split':'train_inner_oof','times':t,'x':x,'y':y,'mask':mask,'references':refs,'short':c.NS['short_boundaries'](meta)})
   receipt.append({'id':id,'original':a['original_sha256'],'feature_sha256':fm[id]['sha256'],'descriptor18_sha256':hashlib.sha256(x.tobytes()).hexdigest(),'native_mask_sha256':hashlib.sha256(mask.tobytes()).hexdigest(),'target_sha256':hashlib.sha256(y.tobytes()).hexdigest(),'native_rows':int(mask.sum()),'references':len(refs)})
 assert len(items)==106 and len({i['original'] for i in items})==77 and sum(len(i['references']) for i in items)==4427 and sum(int(i['mask'].sum()) for i in items)==38374
 dump(out/'input_receipts.json',receipt);return items
def predict_rows(items,scores,threshold):
 return [{'id':i['id'],'original':i['original'],'split':i['split'],'references':i['references'],'short':i['short'],'eligible_samples':int(i['mask'].sum()),'predictions':{'candidate':c.NS['peaks'](i['times'],scores[i['id']],i['mask'],threshold,3.)}} for i in items]
def stopcheck(start,modelstart=None):
 if (H/'STOP').exists():raise InterruptedError('STOPininnerOOF')
 if time.perf_counter()-start>600:raise TimeoutError('600s softtotalbudget exceeded')
 if modelstart is not None and time.perf_counter()-modelstart>45:raise TimeoutError('45s softmodelbudget exceeded')
def fit_linear(fit,held,reg,folder,start):
 x=np.concatenate([i['x'][i['mask']] for i in fit]);y=np.concatenate([i['y'][i['mask']] for i in fit]);mean=x.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(x.astype(np.float64).std(0),1e-6).astype(np.float32);pw=min(20.,float((len(y)-y.sum())/y.sum()));tx=torch.from_numpy(np.clip((x-mean)/std,-10,10));ty=torch.from_numpy(y);torch.manual_seed(200);model=nn.Linear(18,1);nn.init.zeros_(model.weight);nn.init.zeros_(model.bias);opt=torch.optim.Adam(model.parameters(),lr=.03);tick=time.perf_counter();log=[]
 for step in range(600):
  opt.zero_grad(set_to_none=True);bce=F.binary_cross_entropy_with_logits(model(tx).squeeze(1),ty,pos_weight=torch.tensor(pw));loss=bce+reg*model.weight.square().mean();loss.backward();opt.step()
  if step%100==0 or step==599:log.append({'step':step+1,'loss':float(loss.detach())});stopcheck(start,tick)
 wall=time.perf_counter()-tick;name='linear_'+str(reg).replace('.','p');path=folder/(name+'.pt');torch.save({'state_dict':model.state_dict(),'mean':mean,'std':std,'lambda':reg,'steps':600,'positive_weight':pw},path);scores={}
 with torch.inference_mode():
  for i in held:scores[i['id']]=torch.sigmoid(model(torch.from_numpy(np.clip((i['x']-mean)/std,-10,10))).squeeze(1)).numpy()
 return name,scores,{'kind':'linear','parameter':reg,'fit_wall_s':wall,'fit_rows':len(x),'fit_target_mass':float(y.sum()),'positive_weight':pw,'model_path':path.relative_to(R).as_posix(),'model_sha256':c.sha(path),'loss_trace':log,'normalization_mean':mean.tolist(),'normalization_std':std.tolist()}
def fit_tree(fit,held,leaves,folder,start):
 x=np.concatenate([i['x'][i['mask']] for i in fit]);y=np.concatenate([i['y'][i['mask']] for i in fit]);pw=min(20.,float((len(y)-y.sum())/y.sum()));model=HistGradientBoostingRegressor(loss='squared_error',learning_rate=.05,max_iter=20,max_leaf_nodes=leaves,min_samples_leaf=64,l2_regularization=1.,max_bins=255,categorical_features=None,early_stopping=False,warm_start=True,random_state=200);tick=time.perf_counter();chunks=[]
 for trees in range(20,201,20):
  stopcheck(start,tick);model.set_params(max_iter=trees);model.fit(x,y,sample_weight=1+(pw-1)*y);chunks.append(trees)
 wall=time.perf_counter()-tick;name='tree_'+str(leaves);path=folder/(name+'.joblib');joblib.dump(model,path,compress=3);scores={i['id']:np.clip(model.predict(i['x']),0,1).astype(np.float32) for i in held}
 return name,scores,{'kind':'tree','parameter':leaves,'fit_wall_s':wall,'fit_rows':len(x),'fit_target_mass':float(y.sum()),'positive_weight':pw,'model_path':path.relative_to(R).as_posix(),'model_sha256':c.sha(path),'tree_chunks':chunks}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='train_inner_oof_v1');a=ap.parse_args()
 if a.freeze_only:
  path=H/'train_inner_oof_freeze.json';assert not path.exists();dump(path,design());print('TRAIN_INNER_OOF_FROZEN_NO_FIT');return
 assert a.code_commit;protocol=c.read(H/'train_inner_oof_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 assert c.sha(H/'runs/short_linear_v1/descriptors18.npz')==protocol['feature18_sha256'] and c.sha(H/'runs/allocation_v2/allocation.json')==protocol['allocation_sha256'] and c.sha(H/'ai100_explicit_fit_authorization_addendum.json')==protocol['authorization_sha256']
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True});start=time.perf_counter()
 try:
  assert not torch.cuda.is_initialized();torch.set_num_threads(4);items=load_train(out);assert protocol['folds']==fold_plan();merged={};receipts=[];fitcount=0
  with threadpool_limits(limits=4):
   dump(out/'environment.json',{'at':c.now(),'interpreter':sys.executable,'python':sys.version,'platform':platform.platform(),'numpy':np.__version__,'torch':torch.__version__,'sklearn':sklearn.__version__,'torch_cuda_build':torch.version.cuda,'GPU_initialized':False,'threadpools':threadpool_info()})
   for plan in protocol['folds']:
    stopcheck(start);folder=out/f"fold{plan['fold']}";folder.mkdir();fit=[i for i in items if i['id'] in plan['fit_ids']];held=[i for i in items if i['id'] in plan['held_ids']];assert not {i['original'] for i in fit}&{i['original'] for i in held};assert {i['original'] for i in fit}==set(plan['fit_originals']) and {i['original'] for i in held}==set(plan['held_originals']);active=[i for i in fit if i['mask'].any()]
    dump(folder/'split_receipt.json',{'at':c.now(),**plan,'active_fit_ids':[i['id'] for i in active],'active_fit_originals':sorted({i['original'] for i in active}),'fit_native_rows':sum(int(i['mask'].sum()) for i in fit),'held_references':sum(len(i['references']) for i in held),'no_original_overlap':True})
    configs=[('linear',r) for r in (.001,.01,.1)]+[('tree',l) for l in (7,15,31)]
    for kind,param in configs:
     stopcheck(start);name,score,receipt=(fit_linear if kind=='linear' else fit_tree)(fit,held,param,folder,start);assert set(score)==set(plan['held_ids']);old=merged.setdefault(name,{});assert not set(old)&set(score);old.update(score);np.savez_compressed(folder/(name+'_held_scores.npz'),**score);receipts.append({'fold':plan['fold'],**receipt,'held_ids':plan['held_ids']});fitcount+=1;dump(out/'training_receipts.json',receipts)
     dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'train_inner_oof_fitting','state':'TRAINING','run_id':a.run,'current_action':f'train원본내부OOF CPU모델{fitcount}/18완료·검증19새평가0','progress':{'completed':fitcount,'total':18,'unit':'fold별CPU모델'},'latest_result':{'fold':plan['fold'],'held_originals':len(plan['held_originals']),'validation19_new_configs':0,'prior_validation19_configs':120,'GPU_initialized':False,'paid_calls':0},'evidence_paths':['train_inner_oof_freeze.json',f'runs/{a.run}/training_receipts.json'],'next_action':'OOF재생/분할/정규화검산후inner30선택·outer새평가없음','limitations':['AI의사라벨학습','OOF도모델선택용','이전outer노출은사라지지않음','운영교체0']});print('INNER_MODEL',fitcount,18,plan['fold'],name,round(receipt['fit_wall_s'],3),flush=True)
  assert len(merged)==6 and all(set(score)=={i['id'] for i in items} for score in merged.values());scoreout=out/'oof_scores';scoreout.mkdir();table=[];rawcounts=[]
  for name,score in merged.items():
   np.savez_compressed(scoreout/(name+'.npz'),**score);kind='linear' if name.startswith('linear') else 'tree';parameter=float(name.split('_')[1].replace('p','.')) if kind=='linear' else int(name.split('_')[1])
   for threshold in protocol['thresholds']:
    result=c.metric(predict_rows(items,score,threshold),'candidate');table.append({'model':name,'kind':kind,'parameter':parameter,'threshold':threshold,'micro':result['micro']});rawcounts.append({'model':name,'threshold':threshold,'per_clip_counts':[{'id':x['id'],'counts':{t:[x['metrics'][t][k] for k in ('tp','fp','fn')] for t in ('1','3','5')}} for x in result['per_clip']]})
  assert len(table)==30;dump(out/'inner_candidate_table.json',table);dump(out/'inner_per_clip_counts.json',rawcounts);linears=[x for x in table if x['kind']=='linear'];base=max(linears,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],x['parameter'],x['threshold']));bm=base['micro']['3'];trees=[x for x in table if x['kind']=='tree' and x['micro']['3']['precision']>=bm['precision'] and x['micro']['3']['recall']>=bm['recall'] and x['micro']['3']['f1']>bm['f1']+1e-12];besttree=max(trees,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['parameter'],x['threshold'])) if trees else None;selected=besttree or base
  dump(out/'inner_selection_freeze.json',{'at':c.now(),'best_linear_oof':base,'feasible_tree_settings':len(trees),'selected_tree':besttree,'inner_candidate':selected,'inner_config_evaluations':30,'outer_validation19_new_configs':0,'prior_outer_validation19_configs':120,'selection_scope':'OOFusedforhyperparameterselection,notunbiasedfinalperformance;noouteraudit/refitperformed'})
  selectedrows=predict_rows(items,merged[selected['model']],selected['threshold']);dump(out/'inner_candidate_predictions.json',selectedrows);dump(out/'inner_candidate_results.json',c.metric(selectedrows,'candidate'));assert not torch.cuda.is_initialized();dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','CPU_models':18,'folds':3,'train_clips':106,'train_originals':77,'OOF_config_evaluations':30,'outer_validation19_new_configs':0,'prior_outer_validation19_configs':120,'validation19_arrays_decompressed':False,'old_supervised_protected_predictions_used':False,'historical4_feature_target_score_clips':0,'GPU_initialized':False,'wall_s':time.perf_counter()-start,'promotion_allowed':False,'paid_calls':0});print(__import__('json').dumps({'best_linear':base,'selected_tree':besttree,'inner_candidate':selected,'outer_new_configs':0},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
