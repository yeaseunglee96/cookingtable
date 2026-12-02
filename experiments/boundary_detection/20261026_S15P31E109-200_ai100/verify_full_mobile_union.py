"""Independent feature reconstruction, native/common masks, CPU scores and matching."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
import numpy as np,torch
from verify_short_linear import read,sha,safe,peaks,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/full_mobile_union_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/full_mobile_union_verification_v1';out.mkdir(exist_ok=False);torch.set_num_threads(4)
 protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 assert sha(H/'runs/linear_union_v1/results.json')==protocol['parent18_union_results_sha256'] and sha(H/'runs/frozen_compare_v2/predictions.json')==protocol['baseline_predictions_sha256']
 alloc=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']!='test'];fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};base={x['id']:x for x in read(H/'runs/frozen_compare_v2/predictions.json')['strict']};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};receipts={x['id']:x for x in read(P/'full_feature_receipts.json')};items=[];direct=0
 with np.load(P/'descriptors18.npz',allow_pickle=False) as saved,np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as parent:
  for x in alloc:
   id=x['clip_sha256'];fp=R/fm[id]['path'];assert sha(fp)==fm[id]['sha256'] and sha(R/x['project_path'])==x['project_sha256'];project=read(R/x['project_path']);assert all(z['reviewed'] is False for z in project['segments'])
   coverage=[]
   for a,b in sorted((z['start_s'],z['end_s']) for z in project['segments']):
    if coverage and a<=coverage[-1][1]+1e-9:coverage[-1][1]=max(b,coverage[-1][1])
    else:coverage.append([a,b])
   unknown=guards[id]['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(z['at_s']) for z in guards[id]['boundary_candidates'] if 0<z['at_s']<x['duration_s'] and safe(z['at_s'],z['at_s'],coverage,unknown)))
   assert refs==base[id]['references'];np.testing.assert_array_equal(saved[id],parent[id])
   with np.load(fp,allow_pickle=False) as z:t=z['timestamps_s'].copy();support=z['support_intervals_s'].copy();valid=z['difference_valid'].copy();embedding=z['embedding'].copy()
   # Deliberately scalar row reconstruction of the newly added channels.
   e=np.array([row/max(float(np.linalg.norm(row)),1e-8) for row in embedding],np.float32)
   # Vector norm implementation rounding can differ; training's precise frozen FP32 rule is checked too.
   precise=embedding/np.maximum(np.linalg.norm(embedding,axis=1,keepdims=True),1e-8);np.testing.assert_allclose(e,precise,rtol=2e-6,atol=2e-7)
   delta=np.empty_like(precise);delta[0]=0
   for j in range(1,len(t)):delta[j]=np.abs(precise[j]-precise[j-1])
   full=np.concatenate([saved[id],precise,delta],axis=1).astype(np.float32);assert hashlib.sha256(full.tobytes()).hexdigest()==receipts[id]['descriptor_sha256'];direct+=3
   masks={}
   for name,past,future in [('native',4,3),('common',11,8)]:
    mask=[]
    for j in range(len(t)):
     ok=bool(valid[j]) and j>=past and j+future<len(t) and safe(support[j,0],support[j,1],coverage,unknown)
     if ok:ok=all(valid[j-past:j+future+1]) and safe(t[j-past],t[j+future],coverage,unknown)
     mask.append(ok)
    masks[name]=np.array(mask,bool);assert hashlib.sha256(masks[name].tobytes()).hexdigest()==receipts[id][name+'_mask_sha256']
   target=np.zeros(len(t),np.float32)
   for ref in refs:target=np.maximum(target,np.maximum(0,1-np.abs(t-ref)).astype(np.float32))
   assert hashlib.sha256(target.tobytes()).hexdigest()==receipts[id]['target_sha256']
   items.append({'id':id,'original':x['original_sha256'],'split':x['allocation'],'x':full,'t':t,'masks':masks,'target':target,'references':refs,'base':base[id]['predictions']['mobile']})
 assert len(items)==125 and len({i['original'] for i in items})==96
 fit=[i for i in items if i['split']=='train'];active=[i for i in fit if i['masks']['native'].any()];assert len(active)==88 and len({i['original'] for i in active})==71
 xx=np.concatenate([i['x'][i['masks']['native']] for i in fit]);yy=np.concatenate([i['target'][i['masks']['native']] for i in fit]);assert xx.shape==(38374,1170) and float(yy.sum())==3207
 mean=xx.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(xx.astype(np.float64).std(0),1e-6).astype(np.float32);pre=read(P/'prefit_counts.json');np.testing.assert_array_equal(mean,np.array(pre['normalization_mean'],np.float32));np.testing.assert_array_equal(std,np.array(pre['normalization_std'],np.float32));del xx
 table=read(P/'validation_candidates.json');raw=read(P/'validation_predictions.json');reference=read(H/'runs/linear_union_v1/results.json')['validation']['micro']['3'];sel=read(P/'selection_freeze.json');assert reference==sel['reference18D_union_validation'];scores={};errors=[];matchecks=0
 byid={i['id']:i for i in items}
 def reconstruct(i,score,threshold):
  proposed=peaks(i['t'],score,i['masks']['common'],threshold);extra=[p for p in proposed if all(abs(p-b)>3 for b in i['base'])];return sorted(i['base']+extra),extra
 for reg in (.001,.01,.1):
  name='l2_'+str(reg).replace('.','p');ck=torch.load(P/'models'/(name+'.pt'),map_location='cpu',weights_only=False);np.testing.assert_array_equal(ck['mean'],mean);np.testing.assert_array_equal(ck['std'],std);assert ck['state_dict']['weight'].shape==(1,1170) and ck['penalty_denominator']==18 and ck['steps']==600
  w=ck['state_dict']['weight'].numpy().reshape(-1);b=float(ck['state_dict']['bias'].item());scores[reg]={}
  with np.load(P/(name+'_scores.npz'),allow_pickle=False) as z:
   assert set(z.files)==set(byid)
   for i in items:
    logits=np.clip((i['x']-mean)/std,-10,10)@w+b;cpu=1/(1+np.exp(-np.clip(logits,-80,80)));err=float(np.max(np.abs(cpu-z[i['id']])));assert err<1e-5;errors.append(err);scores[reg][i['id']]=z[i['id']].copy()
  for threshold in (.2,.35,.5,.65,.8):
   entry=next(x for x in table if x['lambda']==reg and x['threshold']==threshold);saved=next(x for x in raw if x['config']=={'lambda':reg,'threshold':threshold});assert len(saved['rows'])==19;totals={str(t):np.zeros(3,np.int64) for t in (1,3,5)};added=0
   for row in saved['rows']:
    i=byid[row['id']];assert i['split']=='validation';pred,extra=reconstruct(i,scores[reg][i['id']],threshold);assert row['predictions']['union']==pred and row['added_predictions']==extra and row['baseline_predictions']==i['base'];added+=len(extra)
    for tol in (1,3,5):tp=matchn(pred,i['references'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(i['references'])-tp];matchecks+=1
   for tol,n in totals.items():assert n.tolist()==[entry['micro'][tol][k] for k in ('tp','fp','fn')]
   tp,fp,fn=map(int,totals['3']);p=tp/(tp+fp);r=tp/(tp+fn);f=2*tp/(2*tp+fp+fn);assert entry['feasible']==(p>=reference['precision'] and r>=reference['recall'] and f>reference['f1']+1e-12) and entry['added']==added
 good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['lambda'],x['threshold'])) if good else None;assert selected==sel['selected'];selectedchecks=0;results=read(P/'results.json');rows=read(P/'predictions.json');counts={}
 if selected:
  assert len(rows)==125
  for row in rows:
   i=byid[row['id']];pred,extra=reconstruct(i,scores[selected['lambda']][i['id']],selected['threshold']);assert pred==row['predictions']['union'] and extra==row['added_predictions'] and set(i['base'])<=set(pred)
   for tol in (1,3,5):tp=matchn(pred,i['references'],tol);counts[(i['id'],str(tol))]=[tp,len(pred)-tp,len(i['references'])-tp];selectedchecks+=1
  for scope in ('all_development','train','validation'):
   current=[i for i in items if scope=='all_development' or i['split']==scope]
   for tol in ('1','3','5'):assert np.sum([counts[(i['id'],tol)] for i in current],axis=0).tolist()==[results[scope]['micro'][tol][k] for k in ('tp','fp','fn')]
 else:assert rows==[] and results=={}
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'full_feature_clip_hash_checks':125,'new_channel_direct_checks':direct,'mask_checks':250,'target_clip_checks':125,'native_train_clips':88,'native_train_originals':71,'native_train_rows':38374,'norm_models':3,'CPU_score_replay_clips':len(errors),'max_CPU_GPU_error':max(errors),'validation_hungarian_rows':matchecks,'selected_hungarian_rows':selectedchecks,'feasible':len(good),'selected':selected,'policies':15,'three_family_cumulative_policies':45,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'promotion_allowed':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
