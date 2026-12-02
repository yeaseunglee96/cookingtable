"""Verify immutable65/new64 identity; inspect arrays for125 development clips only."""
from pathlib import Path
import hashlib,json,runpy
from datetime import datetime,timezone
import numpy as np
H=Path(__file__).resolve().parent;R=H.parents[2];OLD=H.with_name('20261022_S15P31E109-128_modular_ai50')
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p)
def main():
 assert read(H/'runs/feature_extract_v1/completion.json')['status']=='COMPLETE'
 runpy.run_path(str(H/'verify_inputs_unchanged.py'))
 out=H/'runs/feature_verification_v1';out.mkdir(exist_ok=False)
 rows=read(H/'runs/allocation_v2/allocation.json');cfg=read(OLD/'features/extractor.json');verified=[]
 for x in rows:
  id=x['clip_sha256'];prior=x['prior_ai50_feature_cache'];p=Path(prior['path']) if prior else H/'features'/f'{id}.npz';rec=read(p.with_suffix('.json'))
  digest=sha(p);assert digest==rec['npz_sha256']
  if prior:assert digest==prior['sha256']
  obj={'media_sha256':id,'extractor':cfg,'sampling_hz':1,'resolution':[224,224],'recorded_crop_xywh':x['crop_xywh'],'crop_application':'already applied in verified clip; no second crop'}
  fp=hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  assert fp==rec['fingerprint'] and obj==rec['fingerprint_inputs']
  item={'id':id,'original_sha256':x['original_sha256'],'split':x['allocation'],'path':p.relative_to(R).as_posix(),'sha256':digest,'fingerprint':fp,'samples':rec['samples'],'origin':'immutable_ai50_cache' if prior else'new_ai100_feature','test4_scope':'opaque file SHA and historical receipt only; no feature array values inspected' if x['allocation']=='test' else'full NumPy schema/PTS/support/finite values verified'}
  if x['allocation']!='test':
   with np.load(p,allow_pickle=False) as z:
    assert str(z['fingerprint'].item())==fp
    t=z['timestamps_s'];n=len(t);assert n==rec['samples'] and t.dtype==np.float64 and n>0 and np.isfinite(t).all() and (np.diff(t)>0).all()
    assert t[0]>=0 and t[-1]<x['duration_s']+.1
    for key,dim in [('embedding',576),('difference',45)]:assert z[key].shape==(n,dim) and z[key].dtype==np.float32 and np.isfinite(z[key]).all()
    for key in ['embedding_valid','difference_valid']:assert z[key].shape==(n,) and z[key].dtype==bool
    assert z['embedding_valid'].all() and not z['difference_valid'][0] and z['difference_valid'][1:].all()
    s=z['support_intervals_s'];assert s.shape==(n,2) and s.dtype==np.float64
    np.testing.assert_array_equal(s[:,1],t);np.testing.assert_array_equal(s[:,0],np.r_[t[0],t[:-1]])
    assert np.all(z['difference'][0]==0)
  verified.append(item)
 assert sum(x['origin']=='immutable_ai50_cache' for x in verified)==65 and sum(x['origin']=='new_ai100_feature' for x in verified)==64
 dump(out/'feature_manifest.json',verified)
 dump(out/'verification.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','clips':129,'originals':len({x['original_sha256'] for x in verified}),'immutable_cache_files':65,'new_files':64,'array_validation_clips':125,'opaque_historical_test_files':4,'samples_all_receipts':sum(x['samples'] for x in verified),'source_sha256':sha(Path(__file__)),'feature_manifest_sha256':sha(out/'feature_manifest.json'),'training':False,'quality':False})
 print('FEATURE_VERIFICATION_PASS',129,125)
if __name__=='__main__':main()
