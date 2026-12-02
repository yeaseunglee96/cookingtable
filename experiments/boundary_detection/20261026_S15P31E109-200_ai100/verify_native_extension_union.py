"""Independent support expansion masks/opportunity/subset/peak/Hungarian checks."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,numpy as np
from verify_short_linear import read,sha,safe,peaks,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/native_extension_union_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/native_extension_union_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 assert sha(H/'runs/linear_union_v1/predictions.json')==protocol['parent_predictions_sha256'] and sha(H/'runs/linear_union_v1/results.json')==protocol['parent_results_sha256']
 parent={x['id']:x for x in read(H/'runs/linear_union_v1/predictions.json')};alloc={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};receipts={x['id']:x for x in read(P/'support_receipts.json')};items={};opportunity_checks=0
 for id,p in parent.items():
  a=alloc[id];assert a['allocation']!='test' and sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256'];project=read(R/a['project_path']);assert all(z['reviewed'] is False for z in project['segments']);coverage=[]
  for l,r in sorted((s['start_s'],s['end_s']) for s in project['segments']):
   if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
   else:coverage.append([l,r])
  unknown=guards[id]['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(z['at_s']) for z in guards[id]['boundary_candidates'] if 0<z['at_s']<a['duration_s'] and safe(z['at_s'],z['at_s'],coverage,unknown)));assert refs==p['references']
  with np.load(R/fm[id]['path'],allow_pickle=False) as z:t=z['timestamps_s'].copy();support=z['support_intervals_s'].copy();valid=z['difference_valid'].copy()
  masks={}
  for name,past,future in [('common_mask',11,8),('native_mask',4,3)]:
   mask=[]
   for j in range(len(t)):
    ok=bool(valid[j]) and j>=past and j+future<len(t) and safe(support[j,0],support[j,1],coverage,unknown)
    if ok:ok=all(valid[j-past:j+future+1]) and safe(t[j-past],t[j+future],coverage,unknown)
    mask.append(ok)
   masks[name]=np.array(mask,bool)
  masks['extension_mask']=masks['native_mask']&~masks['common_mask'];assert np.all(~masks['common_mask']|masks['native_mask'])
  for name,m in masks.items():assert hashlib.sha256(m.tobytes()).hexdigest()==receipts[id][name+'_sha256']
  assert int(masks['common_mask'].sum())==p['eligible_samples'];items[id]={'t':t,'masks':masks,'parent':p}
 assert len(items)==125 and len({x['parent']['original'] for x in items.values()})==96
 opportunity=read(P/'support_opportunity.json')
 for scope in ('all_development','train','validation'):
  current=[i for i in items.values() if scope=='all_development' or i['parent']['split']==scope];assert opportunity[scope]['references']==sum(len(i['parent']['references']) for i in current) and opportunity[scope]['samples']==sum(len(i['t']) for i in current)
  for name in ('common_mask','native_mask','extension_mask'):
   count=sum(int(i['masks'][name].sum()) for i in current);possible=sum(matchn(i['t'][i['masks'][name]].tolist(),i['parent']['references'],3) for i in current);assert count==opportunity[scope]['masks'][name]['samples'] and possible==opportunity[scope]['masks'][name]['relaxed3_matchable_references'];opportunity_checks+=len(current)
 scores={}
 for reg,obj in protocol['score_files'].items():
  assert sha(H/obj['path'])==obj['sha256']
  with np.load(H/obj['path'],allow_pickle=False) as z:scores[float(reg)]={id:z[id].copy() for id in items}
 def combine(id,reg,threshold):
  i=items[id];base=i['parent']['predictions']['union'];proposed=peaks(i['t'],scores[reg][id],i['masks']['native_mask'],threshold);extension=[]
  for at in proposed:
   j=i['t'].tolist().index(at)
   if i['masks']['extension_mask'][j] and all(abs(at-b)>3 for b in base):extension.append(at)
  return sorted(base+extension),extension
 table=read(P/'validation_candidates.json');raw=read(P/'validation_predictions.json');reference=read(H/'runs/linear_union_v1/results.json')['validation']['micro']['3'];validation_checks=0
 for config in protocol['configs']:
  saved=next(x for x in raw if x['config']==config);assert len(saved['rows'])==19;totals={str(t):np.zeros(3,np.int64) for t in (1,3,5)};added=0
  for row in saved['rows']:
   id=row['id'];i=items[id];p=i['parent'];assert p['split']=='validation';pred,extra=combine(id,config['lambda'],config['threshold']);assert row['predictions']['extended_union']==pred and row['added_extension_predictions']==extra and row['parent_common_predictions']==p['predictions']['union'] and row['baseline_predictions']==p['baseline_predictions'];added+=len(extra)
   for tol in (1,3,5):tp=matchn(pred,p['references'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(p['references'])-tp];validation_checks+=1
  entry=next(x for x in table if x['lambda']==config['lambda'] and x['threshold']==config['threshold'])
  for tol,n in totals.items():assert n.tolist()==[entry['micro'][tol][key] for key in ('tp','fp','fn')]
  tp,fp,fn=map(int,totals['3']);pr=tp/(tp+fp);rec=tp/(tp+fn);f1=2*tp/(2*tp+fp+fn);assert entry['added']==added and entry['feasible']==(pr>=reference['precision'] and rec>=reference['recall'] and f1>reference['f1']+1e-12)
 good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],x['lambda'],x['threshold'])) if good else None;assert selected==read(P/'selection_freeze.json')['selected'];rows=read(P/'predictions.json');results=read(P/'results.json');counts={};selected_checks=0;extra_total=0
 assert selected and len(rows)==125
 for row in rows:
  id=row['id'];i=items[id];p=i['parent'];pred,extra=combine(id,selected['lambda'],selected['threshold']);assert pred==row['predictions']['extended_union'] and extra==row['added_extension_predictions'] and set(p['predictions']['union'])<=set(pred);extra_total+=len(extra)
  for tol in (1,3,5):tp=matchn(pred,p['references'],tol);counts[(id,str(tol))]=[tp,len(pred)-tp,len(p['references'])-tp];selected_checks+=1
 for scope in ('all_development','train','validation'):
  current=[id for id,i in items.items() if scope=='all_development' or i['parent']['split']==scope]
  for tol in ('1','3','5'):assert np.sum([counts[(id,tol)] for id in current],axis=0).tolist()==[results[scope]['micro'][tol][key] for key in ('tp','fp','fn')]
  assert results[scope]['eligible_samples']==sum(int(items[id]['masks']['native_mask'].sum()) for id in current)
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'mask_clips':125,'mask_hash_checks':375,'opportunity_hungarian_clip_masks':opportunity_checks,'validation_hungarian_rows':validation_checks,'selected_hungarian_rows':selected_checks,'parent_predictions_preserved':True,'added_candidates_outside_common_only':extra_total,'feasible':len(good),'selected':selected,'new_policies':15,'five_family_config_evaluations':75,'config_counts_not_deduplicated':True,'support_expansion_not_equal_support_model_quality':True,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'promotion_allowed':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
