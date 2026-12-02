"""Verify disjoint125+historical4 coverage and derive descriptive totals only."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metric(n):
 tp,fp,fn=n;return {'tp':tp,'fp':fp,'fn':fn,'precision':tp/(tp+fp) if tp+fp else 0.,'recall':tp/(tp+fn) if tp+fn else 0.,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.}
def main():
 out=H/'runs/full_coverage_verification_v1';out.mkdir(exist_ok=False)
 assert read(H/'runs/result_verification_v1/verification.json')['status']=='PASS'
 assert read(H/'runs/historical4_verification_v1/verification.json')['status']=='PASS'
 protocol=read(H/'historical4_freeze.json');frozen=read(H/'comparison_freeze_v2.json')
 assert sha(H/'runs/frozen_compare_v2/results.json')==protocol['parent125_results_sha256']
 assert read(H/'runs/historical4_confirm_v1/protocol.json')['unchanged_model_policy']==frozen
 for p,d in frozen['source_sha256'].items():assert sha(R/p)==d
 a=read(H/'runs/frozen_compare_v2/predictions.json');b=read(H/'runs/historical4_confirm_v1/predictions.json');alloc=read(H/'runs/allocation_v2/allocation.json');ids={x['clip_sha256'] for x in alloc};identity=[]
 for key in a:
  da={x['id'] for x in a[key]};db={x['id'] for x in b[key]};assert da.isdisjoint(db) and da|db==ids and len(da)==125 and len(db)==4
  original_a={x['original'] for x in a[key]};original_b={x['original'] for x in b[key]};assert original_a.isdisjoint(original_b) and len(original_a|original_b)==100
  assert db=={x['clip_sha256'] for x in alloc if x['allocation']=='test'}
  identity.append({'mask':key,'initial_clips':len(da),'historical_clips':len(db),'total_clips':len(da|db),'total_originals':len(original_a|original_b)})
 ra=read(H/'runs/frozen_compare_v2/results.json');rb=read(H/'runs/historical4_confirm_v1/results.json');combined={}
 for key in ra:
  combined[key]={}
  for method in ('baseline','mobile','fixed_rescue'):
   aa=ra[key]['all_development'][method];bb=rb[key]['historical_exposed_confirmation'][method]
   totals={t:metric([aa['micro'][t][k]+bb['micro'][t][k] for k in ('tp','fp','fn')]) for t in ('1','3','5')}
   for t,v in totals.items():assert v['tp']+v['fn']==5100
   combined[key][method]={'micro':totals,'short_reference_count':aa['short_reference_count']+bb['short_reference_count'],'short_missed':aa['short_missed']+bb['short_missed'],'eligible_samples':aa['eligible_samples']+bb['eligible_samples']}
 ca=read(H/'runs/support_coverage_v1/summary.json')['all_development'];cb=read(H/'runs/historical4_coverage_v1/summary.json')['historical_exposed_confirmation']
 coverage={'clips':129,'originals':100,'samples':ca['samples']+cb['samples'],'point_eligible_references':ca['eligible_point_references']+cb['eligible_point_references'],'raw_references':ca['raw_references']+cb['raw_references'],'masked_point_references':ca['masked_point_references']+cb['masked_point_references'],'masks':{}}
 assert coverage['samples']==70010 and coverage['point_eligible_references']==5100 and coverage['raw_references']==7735-129
 for key in ca['masks']:
  n=ca['masks'][key]['eligible_samples']+cb['masks'][key]['eligible_samples']
  coverage['masks'][key]={'eligible_samples':n,'eligible_fraction':n/coverage['samples'],'opportunity':{str(t):{'relaxed_maximum_matched_references':ca['masks'][key]['opportunity'][str(t)]['relaxed_maximum_matched_references']+cb['masks'][key]['opportunity'][str(t)]['relaxed_maximum_matched_references'],'relaxed_recall_ceiling':(ca['masks'][key]['opportunity'][str(t)]['relaxed_maximum_matched_references']+cb['masks'][key]['opportunity'][str(t)]['relaxed_maximum_matched_references'])/5100} for t in (1,3,5)}}
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','jira':'S15P31E109-200','coverage':coverage,'identity_checks':identity,'combined_descriptive_metrics':combined,
  'scope':'129clips/100originals evaluated successfully; initial125 primary unchanged and historical exposed4 separately confirmed; pooled descriptive arithmetic only, not independent test/generalization evidence',
  'policy_hash_unchanged_after125':True,'training_or_selection_after125':False,'clip_quality_failures':0,'temporary_exclusions_remaining':0,
  'attempt_failure_history':'frozen_compare_v1 status IO failed after82/125; preserved and same-policy v2 complete; not a model-quality failure or a permanently excluded clip',
  'official_final6_registry':'unknown; no disjointness guarantee; no separate official final dataset opened','paid_calls':0,'promotion_allowed':False,'source_sha256':sha(Path(__file__)),
  'inputs_sha256':{p:sha(H/p) for p in ['comparison_freeze_v2.json','historical4_freeze.json','runs/frozen_compare_v2/results.json','runs/historical4_confirm_v1/results.json','runs/result_verification_v1/verification.json','runs/historical4_verification_v1/verification.json']}}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print(json.dumps({'status':'PASS','coverage':coverage,'combined_strict':combined['strict']},indent=2))
if __name__=='__main__':main()
