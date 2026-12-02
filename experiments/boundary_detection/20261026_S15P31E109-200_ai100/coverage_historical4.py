"""Measure support opportunity, separately from model scores; no reference dropping."""
from pathlib import Path
import importlib.util, json
import numpy as np
H=Path(__file__).resolve().parent;R=H.parents[2]
spec=importlib.util.spec_from_file_location('ai100_compare',H/'compare.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
def main():
 assert c.read(H/'runs/feature_extract_v1/completion.json')['status']=='COMPLETE'
 out=H/'runs/historical4_coverage_v1';out.mkdir(exist_ok=False)
 c.dump(out/'protocol.json',{'at':c.now(),'jira':'S15P31E109-200','source_sha256':c.sha(Path(__file__)),'comparison_freeze_sha256':c.sha(H/'comparison_freeze_v2.json'),
  'opportunity_oracle':'All mask-valid sampled timestamps can be emitted simultaneously, no score/peak/NMS constraint, maximum-cardinality one-to-one match. This is a relaxed recall ceiling, not achievable model quality; excludes masked point references but never excludes full-context-blocked eligible refs.',
  'scope':'4 historically exposed test clips/originals only; explicit confirmation authorization; no separate final6 opened'})
 rows=c.read(H/'runs/allocation_v2/allocation.json');sup=c.read(R/'data/ai_training_100_20261021/boundary-supervision.json');guards={x['clip_sha256']:x for x in sup['clips']};result=[]
 for x in rows:
  if x['allocation']!='test':continue
  id=x['clip_sha256'];prior=x['prior_ai50_feature_cache'];p=Path(prior['path']) if prior else H/'features'/f'{id}.npz'
  with np.load(p,allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy()
  g=guards[id];project=c.read(R/x['project_path']);m={'duration_s':x['duration_s'],'segments':project['segments'],'boundary_times_s':[b['at_s'] for b in g['boundary_candidates']],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s']}
  ref=c.NS['eligible_boundaries'](m).tolist();row={'id':id,'split':x['allocation'],'original_sha256':x['original_sha256'],'duration_s':x['duration_s'],'sample_count':len(t),'raw_candidate_references':len(g['boundary_candidates']),'point_eligible_references':len(ref),'masked_point_references':len(g['boundary_candidates'])-len(ref),'masks':{}}
  for key,strict in [('strict',True),('historical_point_sensitivity',False)]:
   mask=c.mask_for(t,s,v,m,strict);validtimes=t[mask].tolist()
   opportunity={str(tol):{'relaxed_maximum_matched_references':len(c.NS['match_boundaries'](validtimes,ref,tol)),
    'individually_reachable_references':sum(any(abs(p-r)<=tol for p in validtimes) for r in ref)} for tol in (1,3,5)}
   row['masks'][key]={'eligible_sample_count':int(mask.sum()),'eligible_fraction':float(mask.mean()),'opportunity':opportunity,'mask_sha256':__import__('hashlib').sha256(mask.tobytes()).hexdigest()}
  result.append(row)
 c.dump(out/'per_clip.json',result)
 totals={}
 for scope in ('historical_exposed_confirmation','test'):
  current=[r for r in result if scope=='historical_exposed_confirmation' or r['split']==scope];n=sum(r['sample_count'] for r in current);ref=sum(r['point_eligible_references'] for r in current)
  totals[scope]={'clips':len(current),'originals':len({r['original_sha256'] for r in current}),'samples':n,'eligible_point_references':ref,'raw_references':sum(r['raw_candidate_references'] for r in current),'masked_point_references':sum(r['masked_point_references'] for r in current),'masks':{}}
  for key in ('strict','historical_point_sensitivity'):
   eligible=sum(r['masks'][key]['eligible_sample_count'] for r in current)
   totals[scope]['masks'][key]={'eligible_samples':eligible,'eligible_fraction':eligible/n,'opportunity':{str(t):{'relaxed_maximum_matched_references':sum(r['masks'][key]['opportunity'][str(t)]['relaxed_maximum_matched_references'] for r in current),'relaxed_recall_ceiling':sum(r['masks'][key]['opportunity'][str(t)]['relaxed_maximum_matched_references'] for r in current)/ref if ref else None,'individually_unreachable_references':ref-sum(r['masks'][key]['opportunity'][str(t)]['individually_reachable_references'] for r in current)} for t in (1,3,5)}}
 c.dump(out/'summary.json',totals);c.dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','clips':len(result),'test4_opened':True,'model_quality':False,'source_sha256':c.sha(Path(__file__))})
 print(json.dumps(totals,indent=2))
if __name__=='__main__':main()
