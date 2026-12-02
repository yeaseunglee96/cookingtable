"""Independent mask/reference checks and Hungarian matching for all result rows."""
import json,hashlib
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
import numpy as np
from scipy.optimize import linear_sum_assignment
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe(a,b,coverage,unknown):return any(a>=l and b<=r for l,r in coverage) and all(b<l or a>r for l,r in unknown)
def counts(pred,ref,tol):
 if not pred or not ref:return [0,len(pred),len(ref)]
 valid=np.abs(np.array(pred)[:,None]-np.array(ref)[None,:])<=tol
 i,j=linear_sum_assignment(-valid.astype(np.float64));tp=int(valid[i,j].sum())
 return [tp,len(pred)-tp,len(ref)-tp]
def main():
 out=H/'runs/historical4_verification_v1';out.mkdir(exist_ok=False)
 parent=H/'runs/historical4_confirm_v1';assert read(parent/'completion.json')['status']=='COMPLETE'
 results=read(parent/'results.json');predictions=read(parent/'predictions.json');alloc=read(H/'runs/allocation_v2/allocation.json');am={x['clip_sha256']:x for x in alloc};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']}
 expected={x['clip_sha256'] for x in alloc if x['allocation']=='test'};assert len(expected)==4
 matrices=0;maskchecks=0;refchecks=0
 for maskkey,data in predictions.items():
  assert {x['id'] for x in data}==expected and len(data)==4
  for item in data:
   x=am[item['id']];id=x['clip_sha256'];assert item['split']==x['allocation'] and item['original']==x['original_sha256']
   prior=x['prior_ai50_feature_cache'];feature=Path(prior['path']) if prior else H/'features'/f'{id}.npz'
   with np.load(feature,allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy()
   project=read(R/x['project_path']);g=guards[id];intervals=sorted((r['start_s'],r['end_s']) for r in project['segments']);coverage=[]
   for a,b in intervals:
    if coverage and a<=coverage[-1][1]+1e-9:coverage[-1][1]=max(b,coverage[-1][1])
    else:coverage.append([a,b])
   unknown=g['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(r['at_s']) for r in g['boundary_candidates'] if 0<r['at_s']<x['duration_s'] and safe(r['at_s'],r['at_s'],coverage,unknown)))
   assert refs==item['references'];refchecks+=1
   mask=[]
   for i,at in enumerate(t):
    ok=bool(v[i]) and safe(float(s[i,0]),float(s[i,1]),coverage,unknown)
    if maskkey=='strict':
     ok=ok and i>=11 and i+8<len(t)
     if ok:ok=all(v[i-11:i+9]) and safe(float(t[i-11]),float(t[i+8]),coverage,unknown)
    mask.append(ok)
   assert sum(mask)==item['eligible_samples']
   validtimes={float(t[i]) for i,b in enumerate(mask) if b}
   for method,pred in item['predictions'].items():
    assert pred==sorted(set(pred)) and all(p in validtimes for p in pred),(id,maskkey,method)
    maskchecks+=len(pred)
   assert set(item['predictions']['mobile'])<=set(item['predictions']['fixed_rescue'])
   assert all(all(abs(p-b)>3 for b in item['predictions']['mobile']) for p in set(item['predictions']['fixed_rescue'])-set(item['predictions']['mobile']))
  for scope in ('historical_exposed_confirmation','test'):
   subset=[x for x in data if scope=='historical_exposed_confirmation' or x['split']==scope]
   for method in ('baseline','mobile','fixed_rescue'):
    saved=results[maskkey][scope][method];total={str(t):np.zeros(3,dtype=np.int64) for t in (1,3,5)};by=defaultdict(lambda:{str(t):np.zeros(3,dtype=np.int64) for t in (1,3,5)})
    assert len(saved['per_clip'])==len(subset)
    smap={r['id']:r for r in saved['per_clip']}
    for x in subset:
     for tol in (1,3,5):
      actual=counts(x['predictions'][method],x['references'],tol);matrices+=1
      row=smap[x['id']]['metrics'][str(tol)];assert actual==[row[k] for k in ('tp','fp','fn')]
      total[str(tol)]+=actual;by[x['original']][str(tol)]+=actual
    for t,n in total.items():
     m=saved['micro'][t];tp,fp,fn=map(int,n);assert [tp,fp,fn]==[m[k] for k in ('tp','fp','fn')]
     assert abs(m['f1']-(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0))<1e-12
    for oid,ts in by.items():
     for t,n in ts.items():assert n.tolist()==[saved['per_original'][oid][t][k] for k in ('tp','fp','fn')]
    assert saved['eligible_samples']==sum(x['eligible_samples'] for x in subset)
 verification={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','hungarian_result_rows':matrices,'reference_set_checks':refchecks,'prediction_mask_checks':maskchecks,'clips':4,'originals':4,'test4_opened':True,'final6_opened':False,'source_sha256':sha(Path(__file__)),'results_sha256':sha(parent/'results.json'),'scope':'Independent explicit coverage/closed-unknown/full-context masks, retained point-reference denominators, source/split identities, additive rescue rule, Hungarian maximum-cardinality matches and clip/split/original counts'}
 (out/'verification.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(verification,indent=2))
if __name__=='__main__':main()
