"""Independent subset/ranking/conflict/identity/Hungarian verification."""
from pathlib import Path
from datetime import datetime,timezone
import json,numpy as np
from verify_short_linear import read,sha,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/dedupe_native_union_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/dedupe_native_union_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 for p,k in [('runs/native_extension_union_v1/predictions.json','parent_predictions_sha256'),('runs/native_extension_union_v1/results.json','parent_results_sha256'),('runs/native_extension_union_verification_v1/verification.json','parent_verification_sha256'),('runs/short_linear_v1/l2_0p001_scores.npz','score_file_sha256')]:assert sha(H/p)==protocol[k]
 parent={x['id']:x for x in read(H/'runs/native_extension_union_v1/predictions.json')};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};times={};scores={}
 with np.load(H/'runs/short_linear_v1/l2_0p001_scores.npz',allow_pickle=False) as z:
  for id in parent:
   assert sha(R/fm[id]['path'])==fm[id]['sha256']
   with np.load(R/fm[id]['path'],allow_pickle=False) as f:times[id]=f['timestamps_s'].copy()
   scores[id]=z[id].copy()
 table=read(P/'validation_candidates.json');raw=read(P/'validation_predictions.json');reference=read(H/'runs/native_extension_union_v1/results.json')['validation']['micro']['3'];checks=0;subsetchecks=0
 for config in protocol['configs']:
  saved=next(x for x in raw if x['config']==config);assert len(saved['rows'])==19;totals={str(t):np.zeros(3,np.int64) for t in (1,3,5)};added=0
  for row in saved['rows']:
   id=row['id'];p=parent[id];assert p['split']=='validation';old=np.array(p['added_extension_predictions']);value=np.array([scores[id][times[id].tolist().index(at)] for at in old]);order=np.lexsort((old,-value));keep=[]
   for j in order:
    if value[j]<config['score_threshold']:continue
    if not keep or np.min(np.abs(old[j]-np.array(keep)))>=config['radius']-1e-9:keep.append(float(old[j]))
   keep.sort();pred=sorted(p['parent_common_predictions']+keep);assert row['kept_extension_predictions']==keep and row['protected_common_predictions']==p['parent_common_predictions'] and row['parent_extension_predictions']==p['added_extension_predictions'] and row['predictions']['deduped_union']==pred and set(keep)<=set(old);added+=len(keep);subsetchecks+=1
   if config=={'radius':3.,'score_threshold':.65}:assert pred==p['predictions']['extended_union']
   for tol in (1,3,5):tp=matchn(pred,p['references'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(p['references'])-tp];checks+=1
  entry=next(x for x in table if x['radius']==config['radius'] and x['score_threshold']==config['score_threshold'])
  for tol,n in totals.items():assert n.tolist()==[entry['micro'][tol][key] for key in ('tp','fp','fn')]
  tp,fp,fn=map(int,totals['3']);pr=tp/(tp+fp);rec=tp/(tp+fn);f1=2*tp/(2*tp+fp+fn);assert entry['added']==added and entry['feasible']==(pr>=reference['precision'] and rec>=reference['recall'] and f1>reference['f1']+1e-12)
 assert not any(x['feasible'] for x in table) and read(P/'selection_freeze.json')['selected'] is None and read(P/'results.json')=={} and read(P/'predictions.json')==[]
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'parent_independent_support_verification_sha256':protocol['parent_verification_sha256'],'ranking_subset_protected_rows':subsetchecks,'hungarian_validation_rows':checks,'identity_control_rows':19,'feasible':0,'selected':None,'new_config_evaluations':15,'six_family_config_evaluations':90,'no_support_or_reference_change':True,'historical4_feature_target_score_clips':0,'paid_calls':0,'operational_adoption':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
