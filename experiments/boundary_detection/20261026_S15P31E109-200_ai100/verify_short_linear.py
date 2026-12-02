"""Independent descriptor/mask/norm/CPU replay and all15 Hungarian checks."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import numpy as np,torch
from scipy.optimize import linear_sum_assignment
H=Path(__file__).resolve().parent;R=H.parents[2];OUT=H/'runs/short_linear_v1'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe(a,b,coverage,unknown):return any(a>=l and b<=r for l,r in coverage) and all(b<l or a>r for l,r in unknown)
def matchn(pred,ref,tol):
 if not pred or not ref:return 0
 matrix=np.abs(np.asarray(pred)[:,None]-np.asarray(ref)[None,:])<=tol;i,j=linear_sum_assignment(-matrix.astype(float));return int(matrix[i,j].sum())
def peaks(t,s,valid,threshold):
 candidates=[i for i in range(1,len(t)-1) if valid[i] and s[i]>=threshold and s[i]>s[i-1] and s[i]>=s[i+1]];picked=[]
 for i in sorted(candidates,key=lambda j:(-float(s[j]),float(t[j]))):
  if all(abs(t[i]-t[j])>=3-1e-9 for j in picked):picked.append(i)
 return [float(t[i]) for i in sorted(picked)]
def main():
 assert read(OUT/'completion.json')['status']=='COMPLETE';out=H/'runs/short_linear_verification_v1';out.mkdir(exist_ok=False)
 alloc=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']!='test'];assert len(alloc)==125
 fmanifest={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};receipts={x['id']:x for x in read(OUT/'input_receipts.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};stored=np.load(OUT/'descriptors18.npz',allow_pickle=False);items=[];descriptor_checks=0
 for x in alloc:
  id=x['clip_sha256'];fp=R/fmanifest[id]['path'];assert sha(fp)==receipts[id]['feature_sha256'];assert sha(R/x['project_path'])==x['project_sha256']
  p=read(R/x['project_path']);coverage=[]
  for a,b in sorted((s['start_s'],s['end_s']) for s in p['segments']):
   if coverage and a<=coverage[-1][1]+1e-9:coverage[-1][1]=max(b,coverage[-1][1])
   else:coverage.append([a,b])
  g=guards[id];unknown=g['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(b['at_s']) for b in g['boundary_candidates'] if 0<b['at_s']<x['duration_s'] and safe(b['at_s'],b['at_s'],coverage,unknown)))
  with np.load(fp,allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy();d=z['difference'].copy();e=z['embedding'].copy()
  e=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8);f=stored[id];assert hashlib.sha256(f.tobytes()).hexdigest()==receipts[id]['descriptor_sha256'] and f.shape==(len(t),18)
  mag=np.linalg.norm(d,axis=1)
  for j in sorted({0,len(t)//2,len(t)-1}):
   expected=[float(mag[j]),float(mag[j]-mag[j-1]) if j else 0.]
   for array in (d,e):
    left=array[(t>=t[j]-2)&(np.arange(len(t))<j)].astype(np.float64);right=array[(np.arange(len(t))>=j)&(t<t[j]+2)].astype(np.float64)
    l=left.mean(0) if len(left) else np.zeros(array.shape[1]);r=right.mean(0) if len(right) else np.zeros(array.shape[1]);ls=float(l@l);rs=float(r@r);dot=float(l@r)
    lv=max(0.,float(np.sum(left*left,axis=1).mean())-ls) if len(left) else 0.;rv=max(0.,float(np.sum(right*right,axis=1).mean())-rs) if len(right) else 0.
    expected.extend([1-dot/max(np.sqrt(ls*rs),1e-8),max(0.,.5*(ls+rs)-dot),lv,rv,ls,rs,len(left)>0,len(right)>0])
   np.testing.assert_allclose(f[j],np.array(expected,np.float32),rtol=1e-5,atol=1e-5);descriptor_checks+=1
  masks={}
  for name,past,future in [('common',11,8),('native',4,3)]:
   m=[]
   for j in range(len(t)):
    ok=bool(v[j]) and safe(s[j,0],s[j,1],coverage,unknown) and j>=past and j+future<len(t)
    if ok:ok=all(v[j-past:j+future+1]) and safe(t[j-past],t[j+future],coverage,unknown)
    m.append(ok)
   masks[name]=np.array(m,bool);assert sum(m)==receipts[id]['eligible_'+name]
  target=np.zeros(len(t),np.float32)
  for r in refs:target=np.maximum(target,np.maximum(0,1-np.abs(t-r)).astype(np.float32))
  items.append({'id':id,'split':x['allocation'],'original':x['original_sha256'],'t':t,'x':f.copy(),'mask':masks,'ref':refs,'target':target})
 stored.close();fit=[x for x in items if x['split']=='train'];val=[x for x in items if x['split']=='validation'];xx=np.concatenate([i['x'][i['mask']['native']] for i in fit]);yy=np.concatenate([i['target'][i['mask']['native']] for i in fit]);mean=xx.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(xx.astype(np.float64).std(0),1e-6).astype(np.float32)
 prefit=read(OUT/'prefit_counts.json');assert len(xx)==prefit['fit_rows']==38374 and float(yy.sum())==prefit['fit_target_mass']==3207
 normalization_checks=0;score_errors=[];matrixchecks=0;candidates=read(OUT/'validation_candidates.json');baseline=read(H/'runs/frozen_compare_v2/results.json')['strict']['validation']['mobile']['micro']['3'];recalculated=[]
 for reg in (.001,.01,.1):
  name='l2_'+str(reg).replace('.','p');ck=torch.load(OUT/'models'/f'{name}.pt',map_location='cpu',weights_only=False);np.testing.assert_array_equal(ck['mean'],mean);np.testing.assert_array_equal(ck['std'],std);normalization_checks+=1
  assert ck['state_dict']['weight'].shape==(1,18) and ck['state_dict']['bias'].shape==(1,) and ck['steps']==600
  model=torch.nn.Linear(18,1).eval();model.load_state_dict(ck['state_dict']);scores=np.load(OUT/f'{name}_scores.npz',allow_pickle=False);assert set(scores.files)=={i['id'] for i in items}
  with torch.inference_mode():
   for i in items:
    cpu=torch.sigmoid(model(torch.from_numpy(np.clip((i['x']-mean)/std,-10,10))).squeeze(1)).numpy();err=float(np.max(np.abs(cpu-scores[i['id']])));assert err<1e-5;score_errors.append(err)
  for threshold in (.2,.35,.5,.65,.8):
   totals={str(t):np.zeros(3,dtype=np.int64) for t in (1,3,5)}
   for i in val:
    pred=peaks(i['t'],scores[i['id']],i['mask']['common'],threshold)
    for tol in (1,3,5):
     tp=matchn(pred,i['ref'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(i['ref'])-tp];matrixchecks+=1
   saved=next(v for v in candidates if v['lambda']==reg and v['threshold']==threshold)
   for tol,n in totals.items():assert n.tolist()==[saved['validation_micro'][tol][k] for k in ('tp','fp','fn')]
   n=totals['3'];tp,fp,fn=map(int,n);p=tp/(tp+fp) if tp+fp else 0.;r=tp/(tp+fn) if tp+fn else 0.;feasible=p>=baseline['precision'] and r>=baseline['recall'];assert feasible==saved['feasible'];recalculated.append(saved)
  scores.close()
 selected=read(OUT/'selection_freeze.json');assert not any(v['feasible'] for v in recalculated) and selected['selected'] is None and selected['fallback']=='frozen MobileNet';assert read(OUT/'results.json')=={} and read(OUT/'predictions.json')=={}
 coverage={}
 for scope in ('all_development','train','validation'):
  subset=[i for i in items if scope=='all_development' or i['split']==scope];denom=sum(len(i['ref']) for i in subset);samples=sum(len(i['t']) for i in subset);coverage[scope]={'point_valid_references':denom,'samples':samples,'masks':{}}
  for mask in ('common','native'):
   available=sum(int(i['mask'][mask].sum()) for i in subset);possible=sum(matchn(i['t'][i['mask'][mask]].tolist(),i['ref'],3) for i in subset)
   coverage[scope]['masks'][mask]={'eligible_samples':available,'fraction':available/samples,'relaxed_3s_matchable_references':possible,'relaxed_3s_recall_ceiling':possible/denom}
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'descriptor_direct_window_checks':descriptor_checks,'mask_clip_checks':250,'train_norm_checks':normalization_checks,'CPU_score_replay_clips':len(score_errors),'max_CPU_GPU_score_error':max(score_errors),'hungarian_validation_rows':matrixchecks,'policies':15,'feasible':0,'selected':None,'fallback':'frozen MobileNet','coverage':coverage,'historical4_feature_target_score_clips':0,'reference_status':'unreviewed_ai_only','scope':'Failed19parameter hypothesis retained; no threshold widening or new training; native opportunity is not classifier quality; no independent final-test claim'}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
