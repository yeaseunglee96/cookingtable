"""Post-selection accounting only; no new policy fitting or semantic GT claims."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 out=H/'runs/linear_union_accounting_v1';out.mkdir(exist_ok=False)
 assert read(H/'runs/linear_union_verification_v1/verification.json')['status']=='PASS'
 b=read(H/'runs/frozen_compare_v2/results.json')['strict']['all_development']['mobile'];n=read(H/'runs/linear_union_v1/results.json')['all_development'];base={x['id']:x for x in b['per_clip']};new={x['id']:x for x in n['per_clip']};rows=read(H/'runs/linear_union_v1/predictions.json');alloc={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};detail=[];cases=[]
 for row in rows:
  id=row['id'];oldpairs=base[id]['metrics']['3']['pairs_s'];newpairs=new[id]['metrics']['3']['pairs_s'];op={p for p,r in oldpairs};np={p for p,r in newpairs};oref={r for p,r in oldpairs};nref={r for p,r in newpairs};old=set(row['baseline_predictions']);added=set(row['added_predictions']);assert old<=set(row['predictions']['union'])
  matched=added&np;unmatched=added-np;lost=op-np;gained=(np&old)-op;tp=len(matched)-len(lost)+len(gained);fp=len(unmatched)+len(lost)-len(gained)
  assert tp==new[id]['metrics']['3']['tp']-base[id]['metrics']['3']['tp'] and fp==new[id]['metrics']['3']['fp']-base[id]['metrics']['3']['fp']
  assert len(nref-oref)-len(oref-nref)==tp
  rec={'id':id,'original_sha256':row['original'],'split':row['split'],'added':len(added),'added_matched':len(matched),'added_unmatched':len(unmatched),'old_prediction_lost_match':len(lost),'old_prediction_gained_match':len(gained),'net_tp':tp,'net_fp':fp,'newly_matched_reference_count':len(nref-oref),'previous_reference_lost_match':len(oref-nref)};detail.append(rec)
  if row['split']=='train':
   a=alloc[id]
   for category,times in [('added_matched_ai_reference',matched),('added_unmatched_ai_reference',unmatched)]:
    for t in sorted(times):cases.append({'clip_sha256':id,'original_sha256':row['original'],'category':category,'at_clip_s':t,'at_original_s':t+a['original_time_offset_s'],'source_group':a['source_group'],'labels_path':a['labels_path'],'project_path':a['project_path'],'usable_media_path':a['usable_media']['path'],'nearest_point_reference_distance_s':min(abs(t-r) for r in row['references']) if row['references'] else None,'human_reviewed':False,'agent_visual_reviewed':False})
 totals={}
 for scope in ('all_development','train','validation'):
  current=[x for x in detail if scope=='all_development' or x['split']==scope];totals[scope]={k:sum(x[k] for x in current) for k in ['added','added_matched','added_unmatched','old_prediction_lost_match','old_prediction_gained_match','net_tp','net_fp','newly_matched_reference_count','previous_reference_lost_match']}
 selected=[]
 for category in ('added_matched_ai_reference','added_unmatched_ai_reference'):
  used=set()
  for item in sorted([x for x in cases if x['category']==category],key=lambda x:(x['clip_sha256'],x['at_clip_s'])):
   if item['original_sha256'] in used:continue
   used.add(item['original_sha256']);selected.append(item)
   if len(used)==6:break
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'totals':totals,'scope':'Exact deterministic3s AI-reference matching accounting; added match counts differ from net TP/FP due to reassignment. Case shortlist train-only,stable order,maxone peroriginal/category,not population-causal evidence. No frames viewed or human flags changed, no policy selection/tuning.',
  'selected_case_count':len(selected),'parent_union_results_sha256':sha(H/'runs/linear_union_v1/results.json'),'parent_baseline_results_sha256':sha(H/'runs/frozen_compare_v2/results.json'),'historical4_accessed':False}
 for name,data in [('summary.json',result),('per_clip.json',detail),('train_case_shortlist.json',selected)]: (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
