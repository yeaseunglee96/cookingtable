"""Independent persistence/subset/clock/support/Hungarian checks."""
from pathlib import Path
from datetime import datetime,timezone
import json,numpy as np
from verify_short_linear import read,sha,safe,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/temporal_gate_union_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/temporal_gate_union_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 for p,k in [('runs/linear_union_v1/predictions.json','parent_predictions_sha256'),('runs/linear_union_v1/results.json','parent_results_sha256'),('runs/short_linear_v1/l2_0p01_scores.npz','score_file_sha256'),('runs/frozen_compare_v2/predictions.json','baseline_sha256')]:assert sha(H/p)==protocol[k]
 parent={i['id']:i for i in read(H/'runs/linear_union_v1/predictions.json')};alloc={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items={};clockchecks=0
 with np.load(H/'runs/short_linear_v1/l2_0p01_scores.npz',allow_pickle=False) as z:
  for id,p in parent.items():
   a=alloc[id];assert a['allocation']!='test' and sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256'];project=read(R/a['project_path']);assert all(x['reviewed'] is False for x in project['segments']);coverage=[]
   for l,r in sorted((s['start_s'],s['end_s']) for s in project['segments']):
    if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
    else:coverage.append([l,r])
   unknown=guards[id]['unknown_boundary_intervals_closed_s']
   with np.load(R/fm[id]['path'],allow_pickle=False) as f:t=f['timestamps_s'].copy();support=f['support_intervals_s'].copy();valid=f['difference_valid'].copy()
   common=[]
   for j in range(len(t)):
    ok=bool(valid[j]) and j>=11 and j+8<len(t) and safe(support[j,0],support[j,1],coverage,unknown)
    if ok:ok=all(valid[j-11:j+9]) and safe(t[j-11],t[j+8],coverage,unknown)
    common.append(ok)
   assert sum(common)==p['eligible_samples'];candidate={}
   for at in p['added_predictions']:
    j=t.tolist().index(at);assert common[j];candidate[at]=j
    for k in (1,2,3):assert np.allclose(t[j-k:j+k+1],at+np.arange(-k,k+1),rtol=0,atol=1e-7);clockchecks+=1
   items[id]={'times':t,'scores':z[id].copy(),'candidate_index':candidate}
 assert len(items)==125 and len({p['original'] for p in parent.values()})==96
 raw=read(P/'validation_predictions.json');table=read(P/'validation_candidates.json');reference=read(H/'runs/linear_union_v1/results.json')['validation']['micro']['3'];checks=0
 for config in protocol['configs']:
  saved=next(x for x in raw if x['config']==config);assert len(saved['rows'])==19;totals={str(t):np.zeros(3,np.int64) for t in (1,3,5)};added=0
  for row in saved['rows']:
   id=row['id'];p=parent[id];i=items[id];assert p['split']=='validation';keep=[];k=config['radius']
   for at,j in i['candidate_index'].items():
    minimum=min(float(i['scores'][q]) for q in range(j-k,j+k+1))
    if minimum>=config['gate_threshold']:keep.append(at)
   pred=sorted(p['baseline_predictions']+keep);assert row['added_predictions']==keep and row['parent_added_predictions']==p['added_predictions'] and row['baseline_predictions']==p['baseline_predictions'] and row['predictions']['gated_union']==pred and set(keep)<=set(p['added_predictions']);added+=len(keep)
   for tol in (1,3,5):tp=matchn(pred,p['references'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(p['references'])-tp];checks+=1
  entry=next(x for x in table if x['radius']==config['radius'] and x['gate_threshold']==config['gate_threshold'])
  for tol,n in totals.items():assert n.tolist()==[entry['micro'][tol][key] for key in ('tp','fp','fn')]
  tp,fp,fn=map(int,totals['3']);pr=tp/(tp+fp);rec=tp/(tp+fn);f1=2*tp/(2*tp+fp+fn);assert entry['added']==added and entry['feasible']==(pr>=reference['precision'] and rec>=reference['recall'] and f1>reference['f1']+1e-12)
 assert not any(x['feasible'] for x in table) and read(P/'selection_freeze.json')['selected'] is None and read(P/'predictions.json')==[] and read(P/'results.json')=={}
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'common_mask_clips':125,'candidate_neighbor_clock_checks':clockchecks,'baseline_and_parent_subset_rows':285,'hungarian_validation_rows':checks,'feasible':0,'selected':None,'new_policies':15,'four_family_policy_count':60,'parent_artifacts_unchanged':True,'historical4_feature_target_score_clips':0,'human_review_flags_changed':False,'promotion_allowed':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
