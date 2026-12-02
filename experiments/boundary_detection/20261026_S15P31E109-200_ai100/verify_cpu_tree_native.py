"""Independent CPU model reload, target/row, peak/support and Hungarian checks."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,time
import numpy as np,joblib,torch
from threadpoolctl import threadpool_limits
from verify_short_linear import read,sha,peaks,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/cpu_tree_native_union_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/cpu_tree_native_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 for path,key in [('runs/short_linear_v1/descriptors18.npz','feature18_sha256'),('runs/native_extension_union_v1/results.json','parent_native_results_sha256'),('runs/linear_union_v1/predictions.json','parent_common_predictions_sha256'),('ai100_explicit_fit_authorization_addendum.json','authorization_addendum_sha256')]:assert sha(H/path)==protocol[key]
 parent={x['id']:x for x in read(H/'runs/native_extension_union_v1/predictions.json')};protected={x['id']:x for x in read(H/'runs/linear_union_v1/predictions.json')};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};allocation={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};masks=read(P/'support_receipts.json');parent_masks={x['id']:x for x in read(H/'runs/native_extension_union_v1/support_receipts.json')};assert all(x==parent_masks[x['id']] for x in masks)
 guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items={};targetmass=0.;rows=0;active=[]
 from verify_short_linear import safe
 with np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as z:
  assert set(z.files)==set(parent)
  for id,p in parent.items():
   a=allocation[id];assert a['allocation']!='test' and sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256'];project=read(R/a['project_path']);assert all(x['reviewed'] is False for x in project['segments']);coverage=[]
   for l,r in sorted((x['start_s'],x['end_s']) for x in project['segments']):
    if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
    else:coverage.append([l,r])
   unknown=guards[id]['unknown_boundary_intervals_closed_s']
   with np.load(R/fm[id]['path'],allow_pickle=False) as f:t=f['timestamps_s'].copy();support=f['support_intervals_s'].copy();v=f['difference_valid'].copy()
   native=[];common=[]
   for j in range(len(t)):
    def ok(past,future):return bool(v[j]) and j>=past and j+future<len(t) and safe(support[j,0],support[j,1],coverage,unknown) and all(v[j-past:j+future+1]) and safe(t[j-past],t[j+future],coverage,unknown)
    native.append(ok(4,3));common.append(ok(11,8))
   native=np.array(native,bool);common=np.array(common,bool);extension=native&~common
   for key,m in [('native_mask',native),('common_mask',common),('extension_mask',extension)]:assert hashlib.sha256(m.tobytes()).hexdigest()==parent_masks[id][key+'_sha256']
   if p['split']=='train':
    y=np.maximum.reduce([np.maximum(0,1-np.abs(t-r)) for r in p['references']]).astype(np.float32) if p['references'] else np.zeros(len(t),np.float32);targetmass+=float(y[native].sum());rows+=int(native.sum())
    if native.any():active.append(id)
   items[id]={'t':t,'native':native,'extension':extension,'features':z[id].copy(),'parent':p,'protected':protected[id]['predictions']['union']}
 assert rows==38374 and targetmass==3207 and len(active)==88 and len({allocation[id]['original_sha256'] for id in active})==71
 pre=read(P/'prefit_counts.json');assert pre['fit_rows']==rows and pre['target_mass']==targetmass;pw=min(20,(rows-targetmass)/targetmass);assert abs(pre['positive_weight']-pw)<1e-6
 scores={};receipts=read(P/'training_receipts.json');errors=[];replay_times=[];reference=read(H/'runs/native_extension_union_v1/results.json')['validation']['micro']['3'];raw=read(P/'validation_predictions.json');table=read(P/'validation_candidates.json');checks=0
 def combine(id,score,threshold):
  i=items[id];proposal=peaks(i['t'],score,i['native'],threshold);extra=[t for t in proposal if i['extension'][i['t'].tolist().index(t)] and all(abs(t-b)>3 for b in i['protected'])];return sorted(i['protected']+extra),extra
 with threadpool_limits(limits=4):
  for leaves in (7,15,31):
   path=P/'models'/f'leaves{leaves}.joblib';receipt=next(x for x in receipts if x['max_leaf_nodes']==leaves);assert sha(path)==receipt['model_sha256'];model=joblib.load(path);params=model.get_params();assert model.n_iter_==200 and params['max_leaf_nodes']==leaves and params['early_stopping'] is False and params['min_samples_leaf']==64 and params['l2_regularization']==1. and params['random_state']==200 and model.n_features_in_==18;scores[leaves]={};tick=time.perf_counter()
   with np.load(P/f'leaves{leaves}_scores.npz',allow_pickle=False) as z:
    assert set(z.files)==set(items)
    for id,i in items.items():replay=np.clip(model.predict(i['features']),0,1).astype(np.float32);err=float(np.max(np.abs(replay-z[id])));assert err==0.;errors.append(err);scores[leaves][id]=z[id].copy()
   replay_times.append({'max_leaf_nodes':leaves,'CPU_reload_predict125_wall_s':time.perf_counter()-tick})
   for threshold in (.2,.35,.5,.65,.8):
    saved=next(x for x in raw if x['config']=={'max_leaf_nodes':leaves,'threshold':threshold});assert len(saved['rows'])==19;totals={str(t):np.zeros(3,np.int64) for t in (1,3,5)};added=0
    for row in saved['rows']:
     id=row['id'];i=items[id];p=i['parent'];assert p['split']=='validation';pred,extra=combine(id,scores[leaves][id],threshold);assert pred==row['predictions']['tree_union'] and extra==row['added_tree_predictions'] and row['protected_common_predictions']==i['protected'];added+=len(extra)
     for tol in (1,3,5):tp=matchn(pred,p['references'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(p['references'])-tp];checks+=1
    entry=next(x for x in table if x['max_leaf_nodes']==leaves and x['threshold']==threshold)
    for tol,n in totals.items():assert n.tolist()==[entry['micro'][tol][key] for key in ('tp','fp','fn')]
    tp,fp,fn=map(int,totals['3']);pr=tp/(tp+fp);rec=tp/(tp+fn);f1=2*tp/(2*tp+fp+fn);assert entry['added']==added and entry['feasible']==(pr>=reference['precision'] and rec>=reference['recall'] and f1>reference['f1']+1e-12)
 good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],-x['max_leaf_nodes'],x['threshold'])) if good else None;assert selected==read(P/'selection_freeze.json')['selected'];final=read(P/'predictions.json');results=read(P/'results.json');selectedchecks=0;counts={}
 if selected:
  assert len(final)==125
  for row in final:
   id=row['id'];i=items[id];p=i['parent'];pred,extra=combine(id,scores[selected['max_leaf_nodes']][id],selected['threshold']);assert pred==row['predictions']['tree_union'] and extra==row['added_tree_predictions'] and set(i['protected'])<=set(pred)
   for tol in (1,3,5):tp=matchn(pred,p['references'],tol);counts[(id,str(tol))]=[tp,len(pred)-tp,len(p['references'])-tp];selectedchecks+=1
  for scope in ('all_development','train','validation'):
   current=[id for id,i in items.items() if scope=='all_development' or i['parent']['split']==scope]
   for tol in ('1','3','5'):assert np.sum([counts[(id,tol)] for id in current],axis=0).tolist()==[results[scope]['micro'][tol][k] for k in ('tp','fp','fn')]
 else:assert final==[] and results=={}
 assert not torch.cuda.is_initialized() and read(P/'completion.json')['GPU_initialized'] is False
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'mask_hash_checks':375,'train_rows':rows,'train_active_clips':88,'train_active_originals':71,'target_mass':targetmass,'CPU_model_reload_score_clips':len(errors),'max_saved_reload_error':max(errors),'CPU_replay_timing':replay_times,'validation_hungarian_rows':checks,'selected_hungarian_rows':selectedchecks,'feasible':len(good),'selected':selected,'seven_family_config_evaluations':105,'GPU_initialized':False,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
