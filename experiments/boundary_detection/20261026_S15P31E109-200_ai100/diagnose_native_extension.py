"""Post-selection exact AI matching and stratum accounting; no tuning."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert read(H/'runs/native_extension_union_verification_v1/verification.json')['status']=='PASS';out=H/'runs/native_extension_accounting_v1';out.mkdir(exist_ok=False)
 b=read(H/'runs/linear_union_v1/results.json')['all_development'];n=read(H/'runs/native_extension_union_v1/results.json')['all_development'];base={x['id']:x for x in b['per_clip']};new={x['id']:x for x in n['per_clip']};alloc={x['clip_sha256']:x for x in read(H/'runs/allocation_v2/allocation.json')};detail=[];cases=[]
 for row in read(H/'runs/native_extension_union_v1/predictions.json'):
  id=row['id'];oldpairs=base[id]['metrics']['3']['pairs_s'];newpairs=new[id]['metrics']['3']['pairs_s'];op={p for p,r in oldpairs};np={p for p,r in newpairs};oref={r for p,r in oldpairs};nref={r for p,r in newpairs};old=set(row['parent_common_predictions']);added=set(row['added_extension_predictions']);assert old<=set(row['predictions']['extended_union'])
  matched=added&np;unmatched=added-np;lost=op-np;gained=(np&old)-op;tp=len(matched)-len(lost)+len(gained);fp=len(unmatched)+len(lost)-len(gained)
  assert tp==new[id]['metrics']['3']['tp']-base[id]['metrics']['3']['tp'] and fp==new[id]['metrics']['3']['fp']-base[id]['metrics']['3']['fp'];assert len(nref-oref)-len(oref-nref)==tp
  detail.append({'id':id,'original_sha256':row['original'],'split':row['split'],'added':len(added),'added_matched':len(matched),'added_unmatched':len(unmatched),'old_prediction_lost_match':len(lost),'old_prediction_gained_match':len(gained),'net_tp':tp,'net_fp':fp,'newly_matched_reference_count':len(nref-oref),'previous_reference_lost_match':len(oref-nref)})
  if row['split']=='train':
   a=alloc[id]
   for category,times in [('added_matched_ai_reference',matched),('added_unmatched_ai_reference',unmatched)]:
    for t in sorted(times):cases.append({'clip_sha256':id,'original_sha256':row['original'],'category':category,'at_clip_s':t,'at_original_s':t+a['original_time_offset_s'],'source_group':a['source_group'],'labels_path':a['labels_path'],'project_path':a['project_path'],'usable_media_path':a['usable_media']['path'],'nearest_point_reference_distance_s':min(abs(t-r) for r in row['references']) if row['references'] else None,'human_reviewed':False,'agent_visual_reviewed':False,'stratum':'native_only_outside_common'})
 totals={}
 for scope in ('all_development','train','validation'):
  current=[x for x in detail if scope=='all_development' or x['split']==scope];totals[scope]={k:sum(x[k] for x in current) for k in ['added','added_matched','added_unmatched','old_prediction_lost_match','old_prediction_gained_match','net_tp','net_fp','newly_matched_reference_count','previous_reference_lost_match']}
 shortlist=[]
 for category in ('added_matched_ai_reference','added_unmatched_ai_reference'):
  used=set()
  for item in sorted((x for x in cases if x['category']==category),key=lambda x:(x['clip_sha256'],x['at_clip_s'])):
   if item['original_sha256'] in used:continue
   used.add(item['original_sha256']);shortlist.append(item)
   if len(used)==6:break
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'totals':totals,'case_count':len(shortlist),'case_policy':'train-only,6matched+6unmatched,maxoneoriginal/category,stableclip/time; not population ratio or semanticGT','frames_viewed':False,'historical4_accessed':False,'human_flags_changed':False,'no_new_policy_or_selection':True,'parent_common_results_sha256':sha(H/'runs/linear_union_v1/results.json'),'extension_results_sha256':sha(H/'runs/native_extension_union_v1/results.json')}
 for name,x in [('summary.json',result),('per_clip.json',detail),('train_case_shortlist.json',shortlist)]: (out/name).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
