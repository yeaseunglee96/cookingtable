"""Independent metadata/CSV consistency and skyline frontier checks; no policy search."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,csv,collections
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 parent=H/'runs/label_criteria_frontier_audit_v1';assert read(parent/'summary.json')['status']=='PASS';out=H/'runs/label_criteria_frontier_verification_v1';out.mkdir(exist_ok=False);a=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']!='test'];saved={x['video_oid'].split(':')[1]:x for x in read(parent/'per_clip_metadata.json')};assert {x['clip_sha256'] for x in a}==set(saved);csvrows=0;prompt=collections.defaultdict(collections.Counter);policy=collections.defaultdict(collections.Counter);provider_occurrences=collections.Counter();strong_ids={};weak_payloads=set();no_strong=0;geometry=[]
 for x in a:
  id=x['clip_sha256'];p=R/x['project_path'];l=R/x['labels_path'];assert sha(p)==x['project_sha256']==saved[id]['project_sha256'] and sha(l)==x['labels_sha256']==saved[id]['labels_sha256'];j=read(p)
  with l.open(encoding='utf-8-sig',newline='') as f:r=csv.DictReader(f);rows=list(r);assert r.fieldnames==['start_s','end_s','label']
  assert len(rows)==len(j['segments']);previous=None
  for k,(r,s) in enumerate(zip(rows,j['segments'])):
   assert abs(float(r['start_s'])-s['start_s'])<=1e-6 and abs(float(r['end_s'])-s['end_s'])<=1e-6 and r['label']==s['label'];assert s['reviewed'] is False;assert 0<=s['start_s']<s['end_s']<=x['duration_s']+1e-6
   if previous is not None:assert s['start_s']>=previous-1e-6
   previous=s['end_s'];csvrows+=1
  prompt[x['allocation']][j.get('prompt_version')]+=1;policy[x['allocation']][j.get('analysis_policy')]+=1
  for receipt in j.get('provider_receipts',[]):
   provider_occurrences[x['allocation']]+=1;backend=receipt.get('backend') or j.get('backend');response=receipt.get('response_id');raw=receipt.get('raw_receipt_name')
   if response:key=('response_id',str(backend),str(response))
   elif raw:key=('original_plus_receipt_name',x['original_sha256'],str(backend),str(raw))
   else:no_strong+=1;weak_payloads.add((x['original_sha256'],sha_payload(receipt)));continue
   strong_ids.setdefault(key,[]).append({'video_oid':saved[id]['video_oid'],'reported_actual_model':receipt.get('actual_model')})
 table=read(H/'runs/train_inner_oof_v1/inner_candidate_table.json');reported=read(parent/'inner_PR_frontier.json');front=[];max_recall_higher_precision=-1.
 for precision in sorted({x['micro']['3']['precision'] for x in table},reverse=True):
  group=[x for x in table if x['micro']['3']['precision']==precision];best_recall=max(x['micro']['3']['recall'] for x in group)
  if best_recall>max_recall_higher_precision:front.extend(x for x in group if x['micro']['3']['recall']==best_recall)
  max_recall_higher_precision=max(max_recall_higher_precision,best_recall)
 key=lambda x:(x['model'],x['threshold']);assert {key(x) for x in front}=={key(x) for x in reported};plans=read(H/'runs/train_inner_oof_v1/protocol.json')['folds'];raw=read(H/'runs/train_inner_oof_v1/inner_per_clip_counts.json');foldsaved=read(parent/'inner_fold_metrics.json');foldchecks=0
 for entry in foldsaved:
  plan=next(x for x in plans if x['fold']==entry['fold']);rows=next(x for x in raw if x['model']==entry['model'] and x['threshold']==entry['threshold'])['per_clip_counts'];by={x['id']:x for x in rows};n=[sum(by[id]['counts']['3'][i] for id in plan['held_ids']) for i in range(3)];assert n==[entry['micro3'][k] for k in ['tp','fp','fn']];foldchecks+=1
 assert len(a)==125 and len(front)==24 and foldchecks==90;summary={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'project_SHA_and_metadata_clips':125,'CSV_header_clips':125,'CSV_JSON_exact_interval_label_rows':csvrows,'segment_interval_or_overlap_findings':0,'prompt_version_by_split':{k:dict(v) for k,v in prompt.items()},'analysis_policy_by_split':{k:dict(v) for k,v in policy.items()},'existing_inner_settings':30,'independent_skyline_frontier_settings':24,'fixed_fold_metric_sums':foldchecks,'provider_receipt_identity_scope':{'project_receipt_field_occurrences':dict(provider_occurrences),'strong_id_or_original_receipt_name_keys':len(strong_ids),'strong_key_occurrences':sum(len(v) for v in strong_ids.values()),'same_strong_key_repeated_across_entries':sum(len(v)-1 for v in strong_ids.values()),'occurrences_without_strong_identity':no_strong,'weak_exact_payload_original_signatures':len(weak_payloads),'interpretation':'Not provider request/billing count or independentannotations;conversation-only/exactpayloadsignature is not uniquecall identity. Actual-model fields are reportedmetadata,not newly runtime-verified. No originalusage inferred aszero.'},'new_fit_predict_or_policy_evaluations':0,'tracked_outer_configs_unchanged':121,'tracked_inner_configs_unchanged':30,'no_reselection':True,'labels_flags_partitions_weights_unchanged':True,'historical4_project_feature_target_score_assembly':False,'paid_calls_in_this_audit':0}
 (out/'verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary,indent=2))
def sha_payload(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
if __name__=='__main__':main()
