"""Independent saved metrics, group selection, PTS support and paired-cache identity."""
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
H=Path(__file__).resolve().parent;R=H.parents[2];V=H/'runs/video_compare_v2'
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
protocol=read(V/'protocol.json');results=read(V/'results.json');base=read(V/'frozen_subset_baselines.json');receipts=read(V/'extraction_receipts.json')
assert len(protocol['subset'])==len(receipts)==8
assert sha(V/'source/video_compare.py')==protocol['source_sha256']
assert sha(V/'source/video_smoke.py')==protocol['helper_source_sha256']
with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest={x['video_id']:x for x in csv.DictReader(f)}
spans=[];jitters=[];steps=[];decoded=[];signals={};cache=[]
for r in receipts:
 p=V/'features'/(r['id']+'.npz');assert sha(p)==r['feature_sha256']
 with np.load(p) as z:z={k:z[k].copy() for k in z.files}
 n=len(z['candidates_s']);assert z['r3d_embedding'].shape==(n,2,2,512) and z['matched112_mobile_embedding'].shape==(n,2,2,576)
 timeline=z['decode_actual_pts_s'];assert np.all(np.diff(timeline)>0);steps.extend(np.diff(timeline).tolist());decoded.append(len(timeline))
 for k,t in enumerate(z['candidates_s']):
  for j,offset in enumerate((1.5,3.)):
   for side,center in enumerate((t-offset,t+offset)):
    if not z['clip_valid'][k,j,side]:continue
    pts=z['clip_actual_pts_s'][k,j,side];assert len(set(pts))==16
    indices=np.searchsorted(timeline,pts);assert np.array_equal(timeline[indices],pts) and np.all(np.diff(indices)==1)
    span=float(pts[-1]-pts[0]);jitter=float(np.max(abs(pts-np.linspace(center-.5,center+.5,16))))
    assert .99<span<1.02 and jitter<.04;spans.append(span);jitters.append(jitter)
 for name,key in [('r3d','r3d_embedding'),('matched112_mobile','matched112_mobile_embedding')]:
  e=z[key];e=e/np.maximum(np.linalg.norm(e,axis=-1,keepdims=True),1e-8)
  signals[(r['id'],name)]={'values':1-(e[:,:,0]*e[:,:,1]).sum(-1),'valid':z['clip_valid'].all(-1)}
 cache.append({'id':r['id'],'oid':r['oid'],'feature_sha256':sha(p),'shared_clip_pts_sha256':hashlib.sha256(z['clip_actual_pts_s'].tobytes()).hexdigest(),
               'shared_clip_valid_sha256':hashlib.sha256(z['clip_valid'].tobytes()).hexdigest(),'clips_encoded':r['clips_encoded']})
def check(result):
 for t in (1,3,5):
  total=np.zeros(3,dtype=int)
  for r in result['per_clip']:
   a=np.array(r['predictions_s']);b=np.array(r['references_s'])
   if len(a) and len(b):ok=abs(a[:,None]-b[None,:])<=t;i,j=linear_sum_assignment(np.where(ok,0,1000000));tp=int(ok[i,j].sum())
   else:tp=0
   v=[tp,len(a)-tp,len(b)-tp];total+=v
   assert v==[r['metrics'][str(t)][k] for k in ('tp','fp','fn')]
  assert total.tolist()==[result['micro'][str(t)][k] for k in ('tp','fp','fn')]
for x in base.values():check(x);assert x['micro']['3']['tp']+x['micro']['3']['fn']==163
group={x['id']:x['group'] for x in protocol['subset']};group_checks=[]
for representation,result in results.items():
 check(result)
 for f in result['folds']:
  assert set(f['fit_ids']).isdisjoint(f['held_ids'])
  assert {group[x] for x in f['fit_ids']}.isdisjoint({group[x] for x in f['held_ids']})
  feasible=[]
  for n,o in enumerate(f['all_options']):
   check(o['fit_result']);check(o['held_result'])
   cfg=o['config']
   if cfg:
    j=0 if cfg['offset_s']==1.5 else 1
    values=np.concatenate([signals[(id,representation)]['values'][:,j][signals[(id,representation)]['valid'][:,j]] for id in f['fit_ids']])
    assert abs(float(np.quantile(values,cfg['q']))-o['threshold'])<1e-6
    m=o['fit_result']['micro']['3']
    if m['precision']>=f['parentfit']['precision']+.02 and m['recall']>=f['fixedfit']['recall']:feasible.append((m['precision'],m['f1'],m['recall'],-n,n))
  chosen=max(feasible)[-1] if feasible else 0
  assert f['selected']==f['all_options'][chosen]['config']
  group_checks.append({'representation':representation,'group':f['held_group'],'feasible_count':len(feasible),'selected':f['selected']})
out={'status':'PASS','source_sha256':sha(Path(__file__)),'subset_videos':8,'reference_count':163,'observed_source_groups':3,
 'actual_clip_span_s':{'min':min(spans),'max':max(spans)},'max_desired_grid_error_s':max(jitters),'decoded_step_s':{'min':min(steps),'median':float(np.median(steps)),'max':max(steps)},
 'clip_side_windows_checked':len(spans),'decoded_frame_count':sum(decoded),'cache_identity':cache,'group_selection_checks':group_checks,
 'checks':['source snapshots/hash','both representations use same saved clip PTS/validity identities','distinct16consecutive actual selected frames/full1s spans','all saved fit/held/final Hungarian counts','fit-only quantile rederived fromcached embeddings','outer groups/selection rule'],
 'scope':'saved PTS/cache/metrics andsource identity; raw RGB byte hashes not captured for every benchmark clip, representative input pairing verified separately; no full recovery or final evaluation'}
(H/'verification_video_features.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps({k:out[k] for k in ('status','actual_clip_span_s','max_desired_grid_error_s','clip_side_windows_checked','decoded_frame_count')},indent=2))
