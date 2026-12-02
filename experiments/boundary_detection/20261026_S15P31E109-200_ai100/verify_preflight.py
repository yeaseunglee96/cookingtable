"""Independent prequality checks of identity allocation and support masks."""
import importlib.util,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
H=Path(__file__).resolve().parent;R=H.parents[2]
spec=importlib.util.spec_from_file_location('ai100_compare',H/'compare.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
rows=c.read(H/'runs/allocation_v2/allocation.json');groups={s:{x['original_sha256'] for x in rows if x['allocation']==s} for s in ('train','validation','test')}
assert len(rows)==129 and len({x['clip_sha256'] for x in rows})==129 and len(set.union(*groups.values()))==100
for a in groups:
 for b in groups:
  if a!=b:assert groups[a].isdisjoint(groups[b])
for x in rows:
 assert x['usable_media']['sha256']==x['clip_sha256'] and x['manifest_human_reviewed'] is False
 assert x['segment_review_flags']=={'false':x['segment_count']}
smoke=c.read(H/'runs/feature_smoke_v1/receipts.json');assert len(smoke)==2
assert smoke[0]['cached_pts_difference_support_equal'] and smoke[0]['cached_embedding_max_abs_error']<=1e-5 and smoke[0]['canonical_fingerprint_equal']
assert smoke[1]['repeat_rgb_pts_equal']
rng=np.random.default_rng(200);cases=0
for n in (1,3,10,20,30,60,101):
 for iteration in range(40):
  times=np.arange(n,dtype=np.float64)+.01;support=np.column_stack([np.r_[times[0],times[:-1]],times]);valid=rng.random(n)>.1;valid[0]=False
  guards=sorted(rng.uniform(0,max(n-1,1),size=4));unknown=[[float(guards[0]),float(guards[1])],[float(guards[2]),float(guards[3])]]
  meta={'duration_s':float(n+1),'segments':[{'start_s':0.,'end_s':float(n+1)}],'unknown_intervals_closed_s':unknown}
  for strict in (False,True):
   got=c.mask_for(times,support,valid,meta,strict);expected=[]
   for i,t in enumerate(times):
    left,right=support[i];ok=bool(valid[i]) and all(right<a or left>b for a,b in unknown)
    if strict:
     ok=ok and i>=11 and i+8<n
     if ok:ok=all(valid[i-11:i+9]) and all(times[i+8]<a or times[i-11]>b for a,b in unknown)
    expected.append(ok)
   np.testing.assert_array_equal(got,np.array(expected,dtype=bool));cases+=1
# Exact closed-interval endpoint contact must be rejected, not just interior overlap.
t=np.arange(60,dtype=np.float64);v=np.ones(60,dtype=bool);s=np.column_stack([np.maximum(0,t-1),t]);m={'duration_s':60.,'segments':[{'start_s':0.,'end_s':60.}],'unknown_intervals_closed_s':[[30.,31.]]}
assert not c.mask_for(t,s,v,m,False)[30:33].any()
assert not c.mask_for(t,s,v,m,True)[22] and not c.mask_for(t,s,v,m,True)[42]
assert c.mask_for(t,s,v,m,True)[21] and c.mask_for(t,s,v,m,True)[43]
freeze=c.read(H/'comparison_freeze_v2.json')
for p,d in freeze['source_sha256'].items():assert c.sha(R/p)==d
result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','random_mask_cases':cases,'closed_endpoint_cases':4,'identity_allocation':'129clips/100originals disjoint split originals','smoke_cached_embedding_max_abs_error':smoke[0]['cached_embedding_max_abs_error'],
 'prior_freeze_v1_retained':True,'freeze_v2_change':'Before any quality evaluation, correct null new-cache metadata handling. No model/threshold/mask/selection change; comparison_freeze.json preserved and v2 hash regenerated.',
 'source_sha256':c.sha(Path(__file__)),'comparison_source_sha256':c.sha(H/'compare.py'),'quality_arrays_evaluated':False,'test4_opened':False,'claims':'Preflight only; not full feature schema or result verification'}
c.dump(H/'verification_preflight.json',result);print(json.dumps(result,indent=2))
