"""Now-authorized historical4 full feature schema, separate from prior opaque audit."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
import numpy as np
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
rows=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']=='test'];assert len(rows)==4
verified=[]
for x in rows:
 p=Path(x['prior_ai50_feature_cache']['path']);sha=hashlib.sha256(p.read_bytes()).hexdigest();assert sha==x['prior_ai50_feature_cache']['sha256']
 with np.load(p,allow_pickle=False) as z:
  t=z['timestamps_s'];n=len(t);assert n>0 and t.dtype==np.float64 and np.isfinite(t).all() and (np.diff(t)>0).all() and t[0]>=0 and t[-1]<x['duration_s']+.1
  for key,dim in [('embedding',576),('difference',45)]:assert z[key].shape==(n,dim) and z[key].dtype==np.float32 and np.isfinite(z[key]).all()
  assert z['embedding_valid'].dtype==bool and z['embedding_valid'].shape==(n,) and z['embedding_valid'].all()
  assert z['difference_valid'].dtype==bool and z['difference_valid'].shape==(n,) and not z['difference_valid'][0] and z['difference_valid'][1:].all() and np.all(z['difference'][0]==0)
  s=z['support_intervals_s'];assert s.shape==(n,2) and s.dtype==np.float64;np.testing.assert_array_equal(s[:,1],t);np.testing.assert_array_equal(s[:,0],np.r_[t[0],t[:-1]])
  fingerprint=str(z['fingerprint'].item());assert fingerprint==read(p.with_suffix('.json'))['fingerprint']
 verified.append({'clip_sha256':x['clip_sha256'],'feature_sha256':sha,'samples':n,'fingerprint':fingerprint})
result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','jira':'S15P31E109-200','scope':'Historical4 explicitly authorized after initial125; full array schema/finite/PTS/support verification now, earlier opaque audit remains unchanged','clips':4,'samples':sum(x['samples'] for x in verified),'files':verified,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(H/'verification_historical4_features.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print('HISTORICAL4_FEATURES_PASS',4)
