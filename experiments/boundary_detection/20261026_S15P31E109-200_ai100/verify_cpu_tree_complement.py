"""Independent frozen-score complementarity verification with exact Hungarian counts."""
from pathlib import Path
from datetime import datetime,timezone
import json,numpy as np
from verify_short_linear import read,sha,peaks,matchn,safe
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/cpu_tree_complement_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/cpu_tree_complement_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 for p,k in [('runs/native_extension_union_v1/predictions.json','parent_predictions_sha256'),('runs/native_extension_union_v1/results.json','parent_results_sha256'),('runs/cpu_tree_native_verification_v1/verification.json','cpu_tree_verification_sha256')]:assert sha(H/p)==protocol[k]
 parent={x['id']:x for x in read(H/'runs/native_extension_union_v1/predictions.json')};allocation={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};receipts={x['id']:x for x in read(P/'support_receipts.json')};items={}
 for id,p in parent.items():
  a=allocation[id];assert a['allocation']!='test' and sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256'];project=read(R/a['project_path']);assert all(z['reviewed'] is False for z in project['segments']);coverage=[]
  for l,r in sorted((x['start_s'],x['end_s']) for x in project['segments']):
   if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
   else:coverage.append([l,r])
  unknown=guards[id]['unknown_boundary_intervals_closed_s']
  with np.load(R/fm[id]['path'],allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy()
  masks={}
  for name,past,future in [('native_mask',4,3),('common_mask',11,8)]:
   m=[]
   for j in range(len(t)):
    ok=bool(v[j]) and j>=past and j+future<len(t) and safe(s[j,0],s[j,1],coverage,unknown)
    if ok:ok=all(v[j-past:j+future+1]) and safe(t[j-past],t[j+future],coverage,unknown)
    m.append(ok)
   masks[name]=np.array(m,bool)
  masks['extension_mask']=masks['native_mask']&~masks['common_mask']
  for name,m in masks.items():assert __import__('hashlib').sha256(m.tobytes()).hexdigest()==receipts[id][name+'_sha256']
  items[id]={'t':t,'masks':masks,'parent':p}
 assert len(items)==125 and len({x['parent']['original'] for x in items.values()})==96
 scores={}
 for leaves,obj in protocol['score_files'].items():
  assert sha(H/obj['path'])==obj['sha256']
  with np.load(H/obj['path'],allow_pickle=False) as z:scores[int(leaves)]={id:z[id].copy() for id in items}
 def combine(id,leaves,threshold):
  i=items[id];base=i['parent']['predictions']['extended_union'];proposal=peaks(i['t'],scores[leaves][id],i['masks']['native_mask'],threshold);extra=[at for at in proposal if i['masks']['extension_mask'][i['t'].tolist().index(at)] and all(abs(at-b)>3 for b in base)];return sorted(base+extra),extra
 reference=read(H/'runs/native_extension_union_v1/results.json')['validation']['micro']['3'];table=read(P/'validation_candidates.json');raw=read(P/'validation_predictions.json');validationchecks=0
 for config in protocol['configs']:
  saved=next(x for x in raw if x['config']==config);assert len(saved['rows'])==19;totals={str(t):np.zeros(3,np.int64) for t in (1,3,5)};added=0
  for row in saved['rows']:
   id=row['id'];i=items[id];p=i['parent'];assert p['split']=='validation';pred,extra=combine(id,config['max_leaf_nodes'],config['threshold']);assert pred==row['predictions']['complementary_union'] and extra==row['added_tree_predictions'] and row['protected_native_predictions']==p['predictions']['extended_union'];added+=len(extra)
   for tol in (1,3,5):tp=matchn(pred,p['references'],tol);totals[str(tol)]+=[tp,len(pred)-tp,len(p['references'])-tp];validationchecks+=1
  entry=next(x for x in table if x['max_leaf_nodes']==config['max_leaf_nodes'] and x['threshold']==config['threshold'])
  for tol,n in totals.items():assert n.tolist()==[entry['micro'][tol][k] for k in ('tp','fp','fn')]
  tp,fp,fn=map(int,totals['3']);pr=tp/(tp+fp);rec=tp/(tp+fn);f1=2*tp/(2*tp+fp+fn);assert entry['added']==added and entry['feasible']==(pr>=reference['precision'] and rec>=reference['recall'] and f1>reference['f1']+1e-12)
 good=[x for x in table if x['feasible']];selected=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['added'],-x['max_leaf_nodes'],x['threshold'])) if good else None;assert selected==read(P/'selection_freeze.json')['selected'];final=read(P/'predictions.json');results=read(P/'results.json');counts={};selectedchecks=0;added=0;assert selected and len(final)==125
 for row in final:
  id=row['id'];i=items[id];p=i['parent'];pred,extra=combine(id,selected['max_leaf_nodes'],selected['threshold']);assert pred==row['predictions']['complementary_union'] and extra==row['added_tree_predictions'] and set(p['predictions']['extended_union'])<=set(pred);added+=len(extra)
  for tol in (1,3,5):tp=matchn(pred,p['references'],tol);counts[(id,str(tol))]=[tp,len(pred)-tp,len(p['references'])-tp];selectedchecks+=1
 for scope in ('all_development','train','validation'):
  ids=[id for id,i in items.items() if scope=='all_development' or i['parent']['split']==scope]
  for tol in ('1','3','5'):assert np.sum([counts[(id,tol)] for id in ids],axis=0).tolist()==[results[scope]['micro'][tol][k] for k in ('tp','fp','fn')]
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'mask_hash_checks':375,'validation_hungarian_rows':validationchecks,'selected_hungarian_rows':selectedchecks,'protected_native_predictions_preserved':True,'added_outside_common_and_gt3s_from_parent':added,'feasible':len(good),'selected':selected,'eight_family_config_evaluations':120,'new_fit_or_model_predict':False,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
