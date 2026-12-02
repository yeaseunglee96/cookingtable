"""Read-only support/provenance audit; no label fitting or model forward."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,numpy as np,torch
from verify_short_linear import read,sha,safe
H=Path(__file__).resolve().parent;R=H.parents[2]
def main():
 out=H/'runs/native_comparability_audit_v1';out.mkdir(exist_ok=False);allocation=read(H/'runs/allocation_v2/allocation.json');groups={s:{x['original_sha256'] for x in allocation if x['allocation']==s} for s in ('train','validation','test')};sources={s:sorted({x['source_group'] for x in allocation if x['allocation']==s}) for s in groups};fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};receipts={x['id']:x for x in read(H/'runs/native_extension_union_v1/support_receipts.json')};reasons=[];refs=0
 for a in [x for x in allocation if x['allocation']!='test']:
  id=a['clip_sha256'];assert sha(R/a['project_path'])==a['project_sha256'] and sha(R/fm[id]['path'])==fm[id]['sha256'];project=read(R/a['project_path']);assert all(x['reviewed'] is False for x in project['segments']);coverage=[]
  for l,r in sorted((x['start_s'],x['end_s']) for x in project['segments']):
   if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
   else:coverage.append([l,r])
  unknown=guards[id]['unknown_boundary_intervals_closed_s']
  with np.load(R/fm[id]['path'],allow_pickle=False) as z:t=z['timestamps_s'].copy();support=z['support_intervals_s'].copy();v=z['difference_valid'].copy()
  native=[];common=[];why={'missing_long_clip_context':0,'invalid_long_difference_context':0,'long_context_coverage_or_closed_unknown':0}
  for j in range(len(t)):
   def mask(past,future):return bool(v[j]) and j>=past and j+future<len(t) and safe(support[j,0],support[j,1],coverage,unknown) and all(v[j-past:j+future+1]) and safe(t[j-past],t[j+future],coverage,unknown)
   n=mask(4,3);c=mask(11,8);native.append(n);common.append(c)
   if n and not c:
    if j<11 or j+8>=len(t):why['missing_long_clip_context']+=1
    else:
     if not all(v[j-11:j+9]):why['invalid_long_difference_context']+=1
     if not safe(t[j-11],t[j+8],coverage,unknown):why['long_context_coverage_or_closed_unknown']+=1
  assert sum(native)==receipts[id]['native_samples'] and sum(common)==receipts[id]['common_samples']
  reasons.append({'id':id,'original':a['original_sha256'],'split':a['allocation'],'extension_samples':sum(n and not c for n,c in zip(native,common)),'reasons_may_overlap':why,'crop_xywh':a.get('crop_xywh',a.get('original_crop_xywh')),'original_keep':a.get('original_keep'),'original_time_offset_s':a['original_time_offset_s'],'project_path':a['project_path'],'feature_sha256':fm[id]['sha256']})
 frozen=read(H/'comparison_freeze_v2.json');checkpoint=R/frozen['model_freeze']['baseline_checkpoint'];assert sha(checkpoint)==frozen['model_freeze']['baseline_checkpoint_sha256'];ck=torch.load(checkpoint,map_location='cpu',weights_only=False);dilations=ck['spec']['dilations'];assert sum(dilations)==7
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'original_counts':{s:len(x) for s,x in groups.items()},'original_intersections':{s+'__'+t:len(groups[s]&groups[t]) for s,t in [('train','validation'),('train','test'),('validation','test')]},'source_groups':sources,'independence_limit':'OID-disjoint originals/clips and different recorded coarse source labels do not establish independent creators/kitchens/channels; playlist labels are broad. Officialfinal6 registry unknown.',
 'clip_guard':'All native hull i-4..i+3 and current difference support entirely annotation-covered, every difference-valid, no closed unknown overlap, clip index bounds exist. Existing exported crop/clip coordinates and manifest offsets preserved; no independent full-original crop semantic audit or re-decode.',
 'long_frozen_mobile':{'same_native_valid_baseline_available':False,'TCN_dilations':dilations,'TCN_sample_radius':sum(dilations),'reason':'Verifier consumes frozen TCN bscore and previous-score derivative; TCN input difference derivative and localpeak neighbors extend raw hull to i-11..i+8. Points failing this hull cannot be treated as same-native valid frozenMobile by merely relaxing mask; padding/truncation or admitting unknown context changes policy/support validity. Conservative valid outputs under native remain the existing common subset; no new baseline forward required.', 'checkpoint_sha256':sha(checkpoint),'frozen_protocol_mask':frozen['mask_primary']},
 'extension_samples':sum(x['extension_samples'] for x in reasons),'rejection_reasons_not_additive':{k:sum(x['reasons_may_overlap'][k] for x in reasons) for k in reasons[0]['reasons_may_overlap']},'new_model_forwards':0,'new_label_fits':0,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'paid_calls':0,'pseudo_label_provenance':'Prior short_linear/full_mobile fits used reviewed:false targets; exploratory pseudo-label fits, not human-reviewed training. Further such fitting held until explicit authorization verified; existing score reuse inherits this limitation.'}
 for name,x in [('summary.json',result),('per_clip.json',reasons)]: (out/name).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
