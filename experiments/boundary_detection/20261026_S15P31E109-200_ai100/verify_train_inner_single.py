"""Independent one-policy audit and labelled-free historical CPU/GPU score drift."""
from pathlib import Path
from datetime import datetime,timezone
import json,numpy as np,torch
from verify_short_linear import read,sha,safe,peaks,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/train_inner_single_audit_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/train_inner_single_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 for path,key in [('runs/train_inner_oof_v1/inner_selection_freeze.json','inner_selection_sha256'),('runs/cpu_tree_complement_v1/results.json','reference_results_sha256'),('runs/short_linear_v1/descriptors18.npz','feature18_sha256'),('runs/allocation_v2/allocation.json','allocation_sha256')]:assert sha(H/path)==protocol[key]
 allocation=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']!='test'];fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items={}
 with np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as z:
  for a in allocation:
   id=a['clip_sha256'];assert sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256'];project=read(R/a['project_path']);assert all(x['reviewed'] is False for x in project['segments']);coverage=[]
   for l,r in sorted((x['start_s'],x['end_s']) for x in project['segments']):
    if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
    else:coverage.append([l,r])
   unknown=guards[id]['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(x['at_s']) for x in guards[id]['boundary_candidates'] if 0<x['at_s']<a['duration_s'] and safe(x['at_s'],x['at_s'],coverage,unknown)))
   with np.load(R/fm[id]['path'],allow_pickle=False) as raw:t=raw['timestamps_s'].copy();s=raw['support_intervals_s'].copy();v=raw['difference_valid'].copy()
   mask=[]
   for j in range(len(t)):
    ok=bool(v[j]) and j>=4 and j+3<len(t) and safe(s[j,0],s[j,1],coverage,unknown)
    if ok:ok=all(v[j-4:j+4]) and safe(t[j-4],t[j+3],coverage,unknown)
    mask.append(ok)
   y=np.zeros(len(t),np.float32)
   for r in refs:y=np.maximum(y,np.maximum(0,1-np.abs(t-r)).astype(np.float32))
   items[id]={'x':z[id].copy(),'t':t,'mask':np.array(mask,bool),'refs':refs,'y':y,'original':a['original_sha256'],'split':a['allocation']}
 fit=[i for i in items.values() if i['split']=='train'];val=[i for i in items.values() if i['split']=='validation'];assert len(fit)==106 and len(val)==19 and not {i['original'] for i in fit}&{i['original'] for i in val};xx=np.concatenate([i['x'][i['mask']] for i in fit]);yy=np.concatenate([i['y'][i['mask']] for i in fit]);assert xx.shape==(38374,18) and float(yy.sum())==3207 and sum(len(i['refs']) for i in val)==581 and sum(len(i['refs']) for i in items.values())==5008
 mean=xx.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(xx.astype(np.float64).std(0),1e-6).astype(np.float32);receipt=read(P/'refit_receipt.json');path=R/receipt['model_path'];assert sha(path)==receipt['model_sha256'];ck=torch.load(path,map_location='cpu',weights_only=False);np.testing.assert_array_equal(ck['mean'],mean);np.testing.assert_array_equal(ck['std'],std);assert ck['lambda']==.01 and ck['steps']==600;model=torch.nn.Linear(18,1).eval();model.load_state_dict(ck['state_dict']);torch.set_num_threads(4);saved=np.load(P/'fixed_candidate_scores.npz',allow_pickle=False);assert set(saved.files)==set(items);errors=[];counts={};checks=0
 rows={x['id']:x for x in read(P/'predictions.json')};assert set(rows)==set(items)
 with torch.inference_mode():
  for id,i in items.items():
   replay=torch.sigmoid(model(torch.from_numpy(np.clip((i['x']-mean)/std,-10,10))).squeeze(1)).numpy();err=float(np.max(np.abs(replay-saved[id])));assert err==0.;errors.append(err);pred=peaks(i['t'],saved[id],i['mask'],.5);assert pred==rows[id]['predictions']['candidate'] and rows[id]['references']==i['refs']
   for tol in (1,3,5):tp=matchn(pred,i['refs'],tol);counts[(id,str(tol))]=[tp,len(pred)-tp,len(i['refs'])-tp];checks+=1
 results=read(P/'results.json')
 for scope in ('all_development','train','validation'):
  ids=[id for id,i in items.items() if scope=='all_development' or i['split']==scope]
  for tol in ('1','3','5'):assert np.sum([counts[(id,tol)] for id in ids],axis=0).tolist()==[results[scope]['micro'][tol][k] for k in ('tp','fp','fn')]
 decision=read(P/'audit_decision.json');reference=read(H/'runs/cpu_tree_complement_v1/results.json')['validation']['micro']['3'];m=results['validation']['micro']['3'];assert decision['candidate_validation']==m and decision['reference_validation']==reference and decision['thresholds_evaluated']==[.5] and decision['no_reselection'] is True;gate=m['precision']>=reference['precision'] and m['recall']>=reference['recall'] and m['f1']>reference['f1']+1e-12;assert gate==decision['meets_prespecified_reference_gate'] is False
 # Label-free numerical comparison with already archived GPU-version scores.
 oldpath=H/'runs/short_linear_v1/l2_0p01_scores.npz';oldproto=read(H/'runs/native_extension_union_v1/protocol.json');assert sha(oldpath)==oldproto['score_files']['0.01']['sha256'];oldck=torch.load(H/'runs/short_linear_v1/models/l2_0p01.pt',map_location='cpu',weights_only=False);np.testing.assert_array_equal(oldck['mean'],mean);np.testing.assert_array_equal(oldck['std'],std);drift=[]
 with np.load(oldpath,allow_pickle=False) as old:
  for id,i in items.items():
   a=peaks(i['t'],saved[id],i['mask'],.5);b=peaks(i['t'],old[id],i['mask'],.5);drift.append({'id':id,'split':i['split'],'max_score_abs_diff':float(np.max(np.abs(saved[id]-old[id]))),'CPU_only_prediction_times':sorted(set(a)-set(b)),'historicalGPU_only_prediction_times':sorted(set(b)-set(a)),'prediction_sets_equal':a==b})
 saved.close();assert not torch.cuda.is_initialized();result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'train_norm_models':1,'CPU_score_replay_clips':125,'max_CPU_saved_replay_error':max(errors),'native_mask_clips':125,'Hungarian_rows':checks,'validation_policy_count':1,'prior_outer_configs':120,'outer_total':121,'prior_inner_configs':30,'meets_reference_gate':False,'no_reselection':True,'historical_score_comparison':{'label_free':True,'max_abs_score_diff':max(x['max_score_abs_diff'] for x in drift),'equal_peak_sets':sum(x['prediction_sets_equal'] for x in drift),'changed_peak_sets':sum(not x['prediction_sets_equal'] for x in drift),'scope':'HistoricalGPUtorch2.7.1+cu128 vs currentCPUtorch2.14.1+cpu;deviceANDlibraryversionsdiffer,notcontrolleddevice-onlyeffect;noadditionalqualitymetricorselectioncomputed'},'GPU_initialized':False,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False}
 for name,x in [('verification.json',result),('historical_score_drift.json',drift)]: (out/name).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
