"""Read-only provenance/criterion metadata and existinginner frontier; no new policy."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,csv,collections,math
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def metric(n):
 t,p,f=map(int,n);return {'tp':t,'fp':p,'fn':f,'precision':t/(t+p) if t+p else 0.,'recall':t/(t+f) if t+f else 0.,'f1':2*t/(2*t+p+f) if 2*t+p+f else 0.}
def field(value):return '(missing)' if value is None else json.dumps(value,ensure_ascii=False,sort_keys=True)
def main():
 out=H/'runs/label_criteria_frontier_audit_v1';out.mkdir(exist_ok=False);allocation=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']!='test'];base=read(H/'runs/frozen_compare_v2/results.json')['strict']['all_development']['mobile'];refcounts={x['id']:len(x['references_s']) for x in base['per_clip']};records=[];geometry=[];counts=collections.defaultdict(collections.Counter);actual=collections.defaultdict(collections.Counter);segments=collections.Counter();authorstates=collections.Counter();afterhash=[]
 fields=['format_version','analysis_policy','prompt_version','prompt_versions','executor_version','sampling_fps','backend','output_language','model','thinking_level']
 for a in allocation:
  id=a['clip_sha256'];p=R/a['project_path'];labels=R/a['labels_path'];assert sha(p)==a['project_sha256'] and sha(labels)==a['labels_sha256'];j=read(p);assert j['sha256']==id;split=a['allocation'];sigs={key:j.get(key) for key in fields};reported=collections.Counter();unknown_receipts=0
  for receipt in j.get('provider_receipts',[]):
   value=receipt.get('actual_model');text=field(value)
   if value is None or (isinstance(value,str) and (not value.strip() or value.strip().lower() in ['unknown','unreported','not reported'])):unknown_receipts+=1;actual[split]['unknown_or_missing']+=1
   elif isinstance(value,str):reported[value]+=1;actual[split]['reported:'+value]+=1
   else:reported['structured:'+hashlib.sha256(text.encode()).hexdigest()]+=1;actual[split]['structured_report_only']+=1
  origin_prompt=collections.Counter();review=collections.Counter();boundaryreview=0;previous_end=None;gap=overlap=0
  for k,s in enumerate(j['segments']):
   review[field(s.get('reviewed'))]+=1;boundaryreview+=s.get('boundary_review_required') is True;origin=s.get('ai_origin');origin_prompt[field(origin.get('prompt_version')) if isinstance(origin,dict) else '(origin_not_mapping)']+=1;l=float(s['start_s']);r=float(s['end_s'])
   if not(math.isfinite(l) and math.isfinite(r) and 0<=l<r<=a['duration_s']+1e-6):geometry.append({'video_oid':'sha256:'+id,'labels_path':a['labels_path'],'project_path':a['project_path'],'segment_index':k,'kind':'invalid_interval','start_s':l,'end_s':r})
   if previous_end is not None:
    if l<previous_end-1e-6:overlap+=1;geometry.append({'video_oid':'sha256:'+id,'labels_path':a['labels_path'],'project_path':a['project_path'],'segment_index':k,'kind':'overlap_in_export_order','start_s':l,'previous_end_s':previous_end})
    if l>previous_end+1e-6:gap+=1
   previous_end=r
  assert set(review)<= {'false'}
  for key,value in sigs.items():counts[split+'|'+key][field(value)]+=1
  segments[split]+=len(j['segments']);authorstates[field(j.get('author'))]+=1;record={'video_oid':'sha256:'+id,'original_video_oid':'sha256:'+a['original_sha256'],'split':split,'labels_path':a['labels_path'],'project_path':a['project_path'],'labels_sha256':a['labels_sha256'],'project_sha256':a['project_sha256'],'duration_s':a['duration_s'],'segment_count':len(j['segments']),'point_valid_refs':refcounts[id],'segment_review_states':dict(review),'boundary_review_required_true':boundaryreview,'gaps_in_export_order':gap,'overlaps_in_export_order':overlap,'metadata_fields':sigs,'reported_actual_model_receipts':dict(reported),'unknown_actual_model_receipts':unknown_receipts,'segment_ai_origin_prompt_fields':dict(origin_prompt),'unqualified_model_field_interpretation':'Storedmodelstringisnotautomaticproofactualruntimeidentity;requested/preferenceandreportedactualreceiptkeptdistinct'};records.append(record);afterhash.append((p,a['project_sha256'],labels,a['labels_sha256']))
 assert len(records)==125 and sum(x['point_valid_refs'] for x in records)==5008
 cohort=[]
 for split,prompt in sorted({(x['split'],field(x['metadata_fields']['prompt_version'])) for x in records}):
  rows=[x for x in records if x['split']==split and field(x['metadata_fields']['prompt_version'])==prompt];duration=sum(x['duration_s'] for x in rows);cohort.append({'split':split,'top_level_prompt_version':prompt,'clips':len(rows),'originals':len({x['original_video_oid'] for x in rows}),'clip_duration_s_sum':duration,'segments':sum(x['segment_count'] for x in rows),'point_valid_refs':sum(x['point_valid_refs'] for x in rows),'point_refs_per_clip_minute':sum(x['point_valid_refs'] for x in rows)/(duration/60),'interpretation':'Clip-durationweighted descriptive density,not independentoriginaltime orquality;oneoriginal may appearinmultiplepromptcohorts'})
 table=read(H/'runs/train_inner_oof_v1/inner_candidate_table.json');assert len(table)==30;front=[]
 for x in table:
  m=x['micro']['3'];dominated=any(y['micro']['3']['precision']>=m['precision'] and y['micro']['3']['recall']>=m['recall'] and (y['micro']['3']['precision']>m['precision'] or y['micro']['3']['recall']>m['recall']) for y in table)
  if not dominated:front.append(x)
 foldplans=read(H/'runs/train_inner_oof_v1/protocol.json')['folds'];raw=read(H/'runs/train_inner_oof_v1/inner_per_clip_counts.json');foldmetrics=[]
 for x in table:
  rows=next(z for z in raw if z['model']==x['model'] and z['threshold']==x['threshold'])['per_clip_counts'];byid={r['id']:r for r in rows}
  for f in foldplans:
   n=[sum(byid[id]['counts']['3'][k] for id in f['held_ids']) for k in range(3)];foldmetrics.append({'model':x['model'],'kind':x['kind'],'parameter':x['parameter'],'threshold':x['threshold'],'fold':f['fold'],'held_originals':len(f['held_originals']),'held_clips':len(f['held_ids']),'micro3':metric(n)})
 assert len(foldmetrics)==90;chosen=read(H/'runs/train_inner_oof_v1/inner_selection_freeze.json')['inner_candidate'];cm=[x for x in foldmetrics if x['model']==chosen['model'] and x['threshold']==chosen['threshold']];assert len(cm)==3
 for p,ph,l,lh in afterhash:assert sha(p)==ph and sha(l)==lh
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'project_SHA_checks':125,'labels_SHA_checks':125,'clips':125,'originals':len({x['original_video_oid'] for x in records}),'point_valid_refs':5008,'metadata_counts':{k:dict(v) for k,v in counts.items()},'reported_actual_model_receipt_counts':{k:dict(v) for k,v in actual.items()},'segment_counts_by_split':dict(segments),'geometry_findings':len(geometry),'cohorts':cohort,'existing_inner_configs':30,'PR_frontier_configs':len(front),'PR_frontier_distinct_outcomes':len({(x['micro']['3']['tp'],x['micro']['3']['fp'],x['micro']['3']['fn']) for x in front}),'fixed_inner_candidate_fold_micro':cm,'new_fit_predict_encoder_decode':False,'new_outer_or_inner_config_evaluations':0,'tracked_outer_configs_unchanged':121,'tracked_inner_configs_unchanged':30,'no_reselection':True,'project_label_or_review_flag_changes':False,'partition_or_weight_changes':False,'historical4_project_feature_target_score_assembly':False,'paid_calls':0,'interpretation':['SameanalysispolicyIDdoesnotproveidenticalsemanticcriteria;prompt/executorversiondifferencesdonotprovequalityrankingorcausalfailure.','Top-levelpromptfieldisnotalwaysper-segmentpromptattribution;explicitmixedcasepreserved.','Unqualifiedstoredmodelstringisnotactualruntimeproof;providerreportedactualfieldsandunknownskeptseparate.','Frontierandfoldmetricsreuseexisting30OOFoutputs,nopoliciesaddedornomodelreselected;OOFisstillselectiondata.','Provenance/reviewstateisnotqualitygradeorautomatictrainingweight;AI100authorizationandcurrentpartitionspreserved.']}
 for name,x in [('summary.json',result),('per_clip_metadata.json',records),('geometry_findings.json',geometry),('inner_PR_frontier.json',front),('inner_fold_metrics.json',foldmetrics)]:put(out/name,x)
 print(json.dumps({'status':'PASS','prompt_by_split':{k:dict(v) for k,v in counts.items() if k.endswith('|prompt_version')},'analysis_policy_by_split':{k:dict(v) for k,v in counts.items() if k.endswith('|analysis_policy')},'actual_model_receipts':result['reported_actual_model_receipt_counts'],'geometry_findings':len(geometry),'frontier_configs':len(front),'frontier_distinct_outcomes':result['PR_frontier_distinct_outcomes'],'fixed_candidate_folds':cm},indent=2))
if __name__=='__main__':main()
