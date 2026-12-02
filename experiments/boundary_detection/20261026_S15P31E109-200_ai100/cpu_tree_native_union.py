"""Finite CPU nonlinear learner over existing18D, same native support and fit rows."""
from pathlib import Path
import argparse,subprocess,traceback,time,platform,sys
import numpy as np,sklearn,joblib,torch
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits,threadpool_info
import compare as c
import native_extension_union as n
H=c.H;R=c.R;dump=n.dump
DOC='https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html'
def design():
 return {'at':c.now(),'jira':'S15P31E109-200','question':'Can a CPU nonlinear learner on the same frozen18D features/targets/native train rows improve extension-candidate decisions over the selected linear18D native extension at the same support?',
 'method':'HistGradientBoostingRegressor weighted squared_error predicts triangular AI target score clipped[0,1]; not a calibrated probability. Changes nonlinear learner AND BCE-to-weightedMSE loss,not a pure architecture ablation.',
 'training':{'assigned_clips':106,'assigned_originals':77,'actual_loss_clips':88,'actual_loss_originals':71,'rows':38374,'features':18,'max_leaf_nodes':[7,15,31],'max_iter':200,'chunk_trees':20,'learning_rate':.05,'min_samples_leaf':64,'l2_regularization':1.,'max_bins':255,'early_stopping':False,'categorical_features':None,'warm_start':True,'random_state':200,'normalization':'none; trees use unchanged raw18D; train histogram bins only','targets':'same max triangular1sec from point-validAIrefs','sample_weight':'1+(min(20,(N-sum(y))/sum(y))-1)*y;train rows only','threads':4,'soft_budget_s_per_model':45,'budget_check':'between20treechunks; possible overshoot by onechunk,STOP betweenchunks/models'},
 'thresholds':[.2,.35,.5,.65,.8],'rule':'Protected prior18Dcommon union predictions unchanged. Newtree rawscore peaks/NMS3 under same native mask; retain ONLY common-outside center >3sec fromallprotectedcommon. This REPLACES priorlinear native additions,not adding to allpreviousnative outputs; same support/reference denominator.',
 'selection':'validation19 only;P>=selectedlinear native-extensionP,R>=itsR,F1>itsF1;highestF1,lowerFP,feweradded,fewerleaves,higherthreshold. None=>keep priorlinear native research policy,operatingMobile unchanged. Freeze precedes train/all125descriptive metric.',
 'scope':'Initial125/96originals; historical4 feature/target/score/normalization/fit/selection/evaluationexcluded;sharedguardJSONparsedwhole;AI100pseudo-label fitting explicitly userauthorized;reviewed:false/provenance unchanged;officialfinal6unknown.',
 'budget':'3CPUmodels*200trees,15policies,no encoder/decode/download/modelAPI/paid/server/environmentchange;CPU-only localexisting sklearn1.9.1;no widening after results.',
 'exposure':'seventhfamily15plusprior90=105plannedconfig evaluations,notunique policies orwholeprojectsearchcount;repeated development validation19,not independent evaluation.',
 'primary_source':{'url':DOC,'read_scope':'official1.9.1 class signature and early_stopping/warm_start/loss/max_leaf_nodes parameters','local_sklearn_version':sklearn.__version__},
 'source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in [Path(__file__),H/'native_extension_union.py',H/'short_linear.py',H/'linear_union.py',H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py']},
 'feature18_sha256':c.sha(H/'runs/short_linear_v1/descriptors18.npz'),'parent_native_results_sha256':c.sha(H/'runs/native_extension_union_v1/results.json'),'parent_native_predictions_sha256':c.sha(H/'runs/native_extension_union_v1/predictions.json'),'parent_common_predictions_sha256':c.sha(H/'runs/linear_union_v1/predictions.json'),'authorization_addendum_sha256':c.sha(H/'ai100_explicit_fit_authorization_addendum.json'),'paid_calls':0,'promotion_allowed':False}

def combine(items,scores,threshold):
 rows=[]
 for i in items:
  candidates=c.NS['peaks'](i['times'],scores[i['id']],i['native_mask'],threshold,3.);extra=[]
  for at in candidates:
   j=int(np.flatnonzero(i['times']==at)[0])
   if i['extension_mask'][j] and all(abs(at-b)>3 for b in i['parent_predictions']):extra.append(at)
  rows.append({'id':i['id'],'original':i['original'],'split':i['split'],'references':i['references'],'short':i['short'],'eligible_samples':int(i['native_mask'].sum()),'protected_common_predictions':i['parent_predictions'],'added_tree_predictions':extra,'predictions':{'tree_union':sorted(i['parent_predictions']+extra)}})
 return rows

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--code-commit');ap.add_argument('--run',default='cpu_tree_native_union_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'cpu_tree_native_union_freeze.json';assert not p.exists();dump(p,design());print('CPU_TREE_FROZEN_NO_FIT');return
 assert a.code_commit;protocol=c.read(H/'cpu_tree_native_union_freeze.json')
 for p,d in protocol['source_sha256'].items():assert c.sha(R/p)==d
 assert subprocess.check_output(['git','show',a.code_commit+':'+Path(__file__).relative_to(R).as_posix()],cwd=R)==Path(__file__).read_bytes()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False);dump(out/'protocol.json',protocol);dump(out/'execution_origin.json',{'at':c.now(),'source_commit':a.code_commit,'source_blob_matches':True})
 try:
  assert c.sha(H/'runs/short_linear_v1/descriptors18.npz')==protocol['feature18_sha256'] and c.sha(H/'runs/native_extension_union_v1/results.json')==protocol['parent_native_results_sha256'] and c.sha(H/'runs/linear_union_v1/predictions.json')==protocol['parent_common_predictions_sha256'];assert not torch.cuda.is_initialized()
  started=time.perf_counter();items=n.load(out);fit=[i for i in items if i['split']=='train'];val=[i for i in items if i['split']=='validation'];active=[i for i in fit if i['native_mask'].any()];assert len(items)==125 and len(fit)==106 and len(val)==19 and len(active)==88 and len({i['original'] for i in active})==71
  with np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as z:features={i['id']:z[i['id']].copy() for i in items};assert set(z.files)=={i['id'] for i in items}
  targets={}
  for i in items:
   y=np.zeros(len(i['times']),np.float32)
   for ref in i['references']:y=np.maximum(y,np.maximum(0,1-np.abs(i['times']-ref)).astype(np.float32))
   targets[i['id']]=y;assert features[i['id']].shape==(len(y),18) and np.isfinite(features[i['id']]).all()
  tx=np.concatenate([features[i['id']][i['native_mask']] for i in fit]);ty=np.concatenate([targets[i['id']][i['native_mask']] for i in fit]);assert tx.shape==(38374,18) and float(ty.sum())==3207.;pw=min(20.,float((len(ty)-ty.sum())/ty.sum()));weights=1+(pw-1)*ty
  dump(out/'prefit_counts.json',{'at':c.now(),'assigned_clips':106,'assigned_originals':77,'actual_loss_clips':88,'actual_loss_originals':71,'fit_rows':len(tx),'target_mass':float(ty.sum()),'positive_weight':pw,'sample_weight_sum':float(weights.sum()),'historical4_loaded':False,'feature18_sha256':protocol['feature18_sha256']})
  reference=c.read(H/'runs/native_extension_union_v1/results.json')['validation']['micro']['3'];table=[];raw=[];receipts=[];allscores={};before_init=torch.cuda.is_initialized()
  with threadpool_limits(limits=4):
   dump(out/'environment.json',{'at':c.now(),'python':sys.version,'interpreter':sys.executable,'platform':platform.platform(),'sklearn':sklearn.__version__,'numpy':np.__version__,'torch':torch.__version__,'torch_cuda_build':torch.version.cuda,'CUDA_initialized_before':before_init,'threadpools':threadpool_info(),'operation':'CPU sklearn fitting andCPUscore prediction; cachedencoder features only; not extraction speed benchmark'})
   for leaves in protocol['training']['max_leaf_nodes']:
    if (H/'STOP').exists():raise InterruptedError('STOPbetweenCPUmodels')
    model=HistGradientBoostingRegressor(loss='squared_error',learning_rate=.05,max_iter=20,max_leaf_nodes=leaves,min_samples_leaf=64,l2_regularization=1.,max_bins=255,categorical_features=None,early_stopping=False,warm_start=True,random_state=200);wall=time.perf_counter();cpu=time.process_time();chunks=[]
    for trees in range(20,201,20):
     if (H/'STOP').exists():raise InterruptedError('STOPbetweenCPUtreechunks')
     model.set_params(max_iter=trees);tick=time.perf_counter();model.fit(tx,ty,sample_weight=weights);chunks.append({'trees':trees,'wall_s':time.perf_counter()-tick});assert model.n_iter_==trees
     if time.perf_counter()-wall>45:raise TimeoutError('CPU45s soft model budget exceeded afterchunk')
    fitwall=time.perf_counter()-wall;fitcpu=time.process_time()-cpu;path=out/'models'/f'leaves{leaves}.joblib';path.parent.mkdir(exist_ok=True);joblib.dump(model,path,compress=3);tick=time.perf_counter();scores={i['id']:np.clip(model.predict(features[i['id']]),0,1).astype(np.float32) for i in items};scorewall=time.perf_counter()-tick;allscores[leaves]=scores;np.savez_compressed(out/f'leaves{leaves}_scores.npz',**scores)
    receipts.append({'max_leaf_nodes':leaves,'iterations':model.n_iter_,'fit_wall_s':fitwall,'fit_process_cpu_s':fitcpu,'score_125clips_wall_s':scorewall,'chunks':chunks,'model_sha256':c.sha(path),'model_bytes':path.stat().st_size,'CPU_only':True})
    for threshold in protocol['thresholds']:
     rows=combine(val,scores,threshold);result=c.metric(rows,'tree_union');m=result['micro']['3'];good=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12;table.append({'max_leaf_nodes':leaves,'threshold':threshold,'micro':result['micro'],'added':sum(len(x['added_tree_predictions']) for x in rows),'feasible':good});raw.append({'config':{'max_leaf_nodes':leaves,'threshold':threshold},'rows':rows})
    dump(out/'training_receipts.json',receipts);dump(out/'validation_candidates.json',table);dump(H/'live_status.json',{'schema_version':'1.0','updated_at':c.now(),'role':'model_research','phase':'cpu_tree_training','state':'TRAINING','run_id':a.run,'current_action':f'CPU히스토그램비선형모델{len(receipts)}/3개학습·검증완료','progress':{'completed':len(receipts),'total':3,'unit':'CPU모델'},'latest_result':{'actual_loss_rows':38374,'GPU_initialized':torch.cuda.is_initialized(),'paid_calls':0},'evidence_paths':[f'runs/{a.run}/training_receipts.json','cpu_tree_native_union_freeze.json'],'next_action':'사전15설정만선택·CPU재생/매칭검산·MR보존','limitations':['AI의사라벨학습','동일검증19반복','loss/모델계열함께변경','운영교체0']})
  dump(out/'validation_predictions.json',raw);good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],-x['max_leaf_nodes'],x['threshold'])) if good else None;dump(out/'selection_freeze.json',{'at':c.now(),'selected':selected,'reference_linear_native_validation':reference,'candidate_table_sha256':c.sha(out/'validation_candidates.json'),'seven_family_config_evaluations':105,'historical4_optimized':False})
  rows=combine(items,allscores[selected['max_leaf_nodes']],selected['threshold']) if selected else [];results={scope:c.metric([i for i in rows if scope=='all_development' or i['split']==scope],'tree_union') for scope in ('all_development','train','validation')} if selected else {};dump(out/'predictions.json',rows);dump(out/'results.json',results);assert not torch.cuda.is_initialized()
  dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','selected':selected,'feasible':len(good),'models':3,'config_evaluations':15,'seven_family_config_evaluations':105,'CPU_training':True,'GPU_initialized':False,'new_encoder':False,'historical4_loaded':False,'wall_s':time.perf_counter()-started,'promotion_allowed':False,'paid_calls':0});print(__import__('json').dumps({'selected':selected,'feasible':len(good),'metrics':{k:v['micro']['3'] for k,v in results.items()}},indent=2))
 except BaseException:dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
