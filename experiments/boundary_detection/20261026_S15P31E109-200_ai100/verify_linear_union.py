"""Independent union-rule, mask, Hungarian and validation-only choice checks."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
import numpy as np
from verify_short_linear import read,sha,safe,peaks,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/linear_union_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/linear_union_verification_v1';out.mkdir(exist_ok=False)
 protocol=read(H/'linear_union_freeze.json');assert sha(H/'runs/frozen_compare_v2/predictions.json')==protocol['baseline_predictions_sha256'];assert sha(H/'runs/frozen_compare_v2/results.json')==protocol['baseline_results_sha256']
 base={x['id']:x for x in read(H/'runs/frozen_compare_v2/predictions.json')['strict']};alloc={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items={}
 for id,b in base.items():
  x=alloc[id];assert x['allocation']!='test';assert sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/x['project_path'])==x['project_sha256']
  with np.load(R/fm[id]['path'],allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy()
  project=read(R/x['project_path']);coverage=[]
  for a,e in sorted((s['start_s'],s['end_s']) for s in project['segments']):
   if coverage and a<=coverage[-1][1]+1e-9:coverage[-1][1]=max(e,coverage[-1][1])
   else:coverage.append([a,e])
  unknown=guards[id]['unknown_boundary_intervals_closed_s'];mask=[]
  for j in range(len(t)):
   ok=bool(v[j]) and j>=11 and j+8<len(t) and safe(s[j,0],s[j,1],coverage,unknown)
   if ok:ok=all(v[j-11:j+9]) and safe(t[j-11],t[j+8],coverage,unknown)
   mask.append(ok)
  assert sum(mask)==b['eligible_samples'];items[id]={**b,'t':t,'mask':np.array(mask,bool)}
 assert len(items)==125 and len({x['original'] for x in items.values()})==96
 score={}
 for reg,obj in protocol['score_files'].items():
  assert sha(H/obj['path'])==obj['sha256']
  with np.load(H/obj['path'],allow_pickle=False) as z:score[float(reg)]={id:z[id].copy() for id in items}
 raw=read(P/'validation_predictions.json');table=read(P/'validation_candidates.json');baseline=read(P/'selection_freeze.json')['baseline_validation'];recomputed=[];checks=0
 for config in protocol['configs']:
  saved=next(x for x in raw if x['config']==config);assert len(saved['rows'])==19;total={str(t):np.zeros(3,dtype=np.int64) for t in (1,3,5)};added=0
  for row in saved['rows']:
   i=items[row['id']];assert i['split']=='validation';bp=i['predictions']['mobile'];proposal=peaks(i['t'],score[config['lambda']][i['id']],i['mask'],config['threshold']);extra=[p for p in proposal if all(abs(p-b)>3 for b in bp)];expected=sorted(bp+extra)
   assert row['baseline_predictions']==bp and row['added_predictions']==extra and row['predictions']['union']==expected and row['references']==i['references'];added+=len(extra)
   for tol in (1,3,5):tp=matchn(expected,i['references'],tol);total[str(tol)]+=[tp,len(expected)-tp,len(i['references'])-tp];checks+=1
  entry=next(x for x in table if x['lambda']==config['lambda'] and x['threshold']==config['threshold'])
  for t,n in total.items():assert n.tolist()==[entry['micro'][t][k] for k in ('tp','fp','fn')]
  assert entry['added']==added;tp,fp,fn=map(int,total['3']);p=tp/(tp+fp);r=tp/(tp+fn);f=2*tp/(2*tp+fp+fn);good=p>=baseline['precision'] and r>=baseline['recall'] and f>baseline['f1']+1e-12;assert good==entry['feasible'];recomputed.append(entry)
 feasible=[x for x in recomputed if x['feasible']];selected=max(feasible,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['lambda'],x['threshold'])) if feasible else None;assert selected==read(P/'selection_freeze.json')['selected']
 final=read(P/'predictions.json');results=read(P/'results.json');selected_checks=0;extra_count=0
 assert selected and len(final)==125
 counts={}
 for row in final:
  i=items[row['id']];bp=i['predictions']['mobile'];proposal=peaks(i['t'],score[selected['lambda']][i['id']],i['mask'],selected['threshold']);extra=[p for p in proposal if all(abs(p-b)>3 for b in bp)];expected=sorted(bp+extra)
  assert row['baseline_predictions']==bp and row['added_predictions']==extra and row['predictions']['union']==expected and set(bp)<=set(expected);extra_count+=len(extra)
  for tol in (1,3,5):tp=matchn(expected,i['references'],tol);counts[(i['id'],str(tol))]=[tp,len(expected)-tp,len(i['references'])-tp];selected_checks+=1
 for scope in ('all_development','train','validation'):
  current=[i for i in items.values() if scope=='all_development' or i['split']==scope]
  for tol in ('1','3','5'):
   n=np.sum([counts[(i['id'],tol)] for i in current],axis=0).tolist();assert n==[results[scope]['micro'][tol][k] for k in ('tp','fp','fn')]
  assert results[scope]['eligible_samples']==sum(i['eligible_samples'] for i in current)
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'independent_helper_sha256':sha(H/'verify_short_linear.py'),'validation_hungarian_rows':checks,'selected_hungarian_rows':selected_checks,'mask_clips':125,'originals':96,'original_predictions_preserved':True,'added_candidates':extra_count,'validation_policies':15,'feasible':len(feasible),'selected':selected,'historical4_feature_target_score_clips':0,'parent_scores_and_baseline_sha_unchanged':True,'cumulative_family_policies':30,'scope':'Repeatedly exposed development selection; validation P/R maintained but all125 precision decreases; no generalization/statistical improvement/deployment claim','promotion_allowed':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
