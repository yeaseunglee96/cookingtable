"""Independent matching, gate selection, quantile provenance and visual identity."""
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
H=Path(__file__).resolve().parent;R=H.parents[2];G=H/'runs/persistence_gate_v1';C=H/'runs/case_diagnostic_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
folds=read(G/'folds.json');chosen=read(G/'results.json');parent=read(H/'runs/paper_rescue_v1/results.json')
groups={i['id']:i['group'] for i in read(G/'input_checks.json')};pools=[]
def check(result):
 for t in (1,3,5):
  counts=np.zeros(3,dtype=int)
  for r in result['per_clip']:
   a=np.array(r['predictions_s']);b=np.array(r['references_s'])
   if len(a) and len(b):ok=abs(a[:,None]-b[None,:])<=t;i,j=linear_sum_assignment(np.where(ok,0,1000000));tp=int(ok[i,j].sum())
   else:tp=0
   nums=[tp,len(a)-tp,len(b)-tp];counts+=nums
   assert nums==[r['metrics'][str(t)][k] for k in ('tp','fp','fn')]
  assert counts.tolist()==[result['micro'][str(t)][k] for k in ('tp','fp','fn')]
for f in folds:
 fit=set(f['fit_ids']);held=set(f['held_ids']);assert not fit&held
 assert {groups[i] for i in fit}.isdisjoint({groups[i] for i in held})
 feasible=[]
 for k,o in enumerate(f['all_options']):
  check(o['fit_result']);check(o['held_result'])
  if o['gate']:
   pool=[r['signal'] for r in o['prediction_receipts'] if r['id'] in fit and r['signal']['valid']]
   for signal in ('persistent_cosine_distance','motion_regime_change'):
    assert abs(float(np.quantile([s[signal] for s in pool],o['gate']['q']))-o['threshold'][signal])<1e-12
   m=o['fit_result']['micro']['3']
   if m['precision']>=f['ungated_fit_metric']['precision']+.02 and m['recall']>=f['fixed_mobile_fit_metric']['recall']:feasible.append(k)
 assert feasible==[] and f['selected_gate'] is None
check(chosen);assert chosen['micro']==parent['micro']
for k in range(7):
 rows=[r for f in folds for r in f['all_options'][k]['held_result']['per_clip']]
 totals={str(t):{} for t in (1,3,5)}
 for t in (1,3,5):
  tp,fp,fn=(sum(r['metrics'][str(t)][q] for r in rows) for q in ('tp','fp','fn'))
  totals[str(t)]={'tp':tp,'fp':fp,'fn':fn,'precision':tp/(tp+fp),'recall':tp/(tp+fn),'f1':2*tp/(2*tp+fp+fn)}
 pools.append({'gate':folds[0]['all_options'][k]['gate'],'micro':totals,'status':'diagnostic_all_policy_output_not_selected_on_held'})
visual=read(C/'visual_review.json');assert sha(C/'cases.json')==visual['parent_cases_sha256']
for c in visual['observations']:assert sha(R/c['image_path'])==c['image_sha256']
summary=read(C/'summary.json');assert sum(summary[g]['remaining_fn_s'] for g in ('hydrated','cache_only'))==75
assert sum(summary[g]['added_predictions_s'] for g in ('hydrated','cache_only'))==52
assert sum(summary[g]['added_unmatched_s'] for g in ('hydrated','cache_only'))==30
(G/'all_policy_aggregate.json').write_text(json.dumps(pools,indent=2),encoding='utf-8')
v={'status':'PASS','at_source_hash':sha(Path(__file__)),'scope':'Hungarian cardinality all7options x6fold fit/held x3tolerances; quantiles rederived fromfit candidates; source groups; fallback rules;22image hashes and accounting',
   'visual_reinspection_by_this_script':False,'actual_continuous_video_validation':False,'hypothesis_supported':False,
   'source_artifacts':{str(p.relative_to(H)).replace('\\','/'):sha(p) for p in [G/'protocol.json',G/'folds.json',G/'results.json',C/'summary.json',C/'visual_review.json']}}
(H/'verification_gate.json').write_text(json.dumps(v,indent=2),encoding='utf-8');print('GATE_VERIFICATION_PASS')
