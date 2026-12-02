"""Publish a local completed-round handoff only after all verification gates pass."""
from pathlib import Path
import json,hashlib,time
from datetime import datetime,timezone
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
 for i in range(40):
  try:
   t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p);return
  except PermissionError:
   if i==39:raise
   time.sleep(min(.025*(i+1),.5))
now=datetime.now(timezone.utc).isoformat()
for p in ['runs/feature_extract_v1/completion.json','runs/frozen_compare_v2/completion.json','runs/support_coverage_v1/completion.json']:assert read(H/p)['status']=='COMPLETE'
for p in ['verification_preflight.json','verification_inputs_unchanged.json','verification_model_support.json','runs/feature_verification_v1/verification.json','runs/result_verification_v1/verification.json','browser_final_verification_v2.json']:assert read(H/p)['status']=='PASS'
results=read(H/'runs/frozen_compare_v2/results.json');coverage=read(H/'runs/support_coverage_v1/summary.json');extraction=read(H/'runs/feature_extract_v1/completion.json')
summary={'schema_version':'1.0','at':now,'jira':'S15P31E109-200','phase':'frozen_initial_ai100_comparison','round_status':'VERIFIED','research_status':'active_pending_coordination','promotion_allowed':False,
 'reference_status':'unreviewed_ai_only','inventory':{'originals':100,'clips':129,'segments_all_reviewed_false':7735,'usable_local_media':129,'download_bytes':0},
 'quality_scope':{'originals':96,'clips':125,'train_originals':77,'train_clips':106,'validation_originals':19,'validation_clips':19,'historical_test_originals_omitted':4,'historical_test_clips_omitted':4,'historical_test4_independent':False,'official_final6_registry':'unknown, no disjointness guarantee; not an official final evaluation'},
 'features':{'immutable_reused':65,'newly_extracted':64,'new_extraction':extraction},
 'metrics':{mask:{scope:{method:{'micro':v['micro'],'short_reference_count':v['short_reference_count'],'short_missed':v['short_missed'],'eligible_samples':v['eligible_samples'],'fp_per_eligible_sample_minute':v['fp_per_eligible_sample_minute']} for method,v in methods.items()} for scope,methods in scopes.items()} for mask,scopes in results.items()},
 'support_coverage':coverage,'training':False,'paid_calls':0,'artifact_scope':'local, uncommitted, unshared; no Git push/merge or runtime promotion',
 'interpretation':'Fixed-policy development AI-reference agreement only. Primary strict common context vs historical point sensitivity. Recall includes all point-valid refs even when full-context mask blocks them; report relaxed opportunity ceiling before attributing low scores to model quality.',
 'next_action':'조율 세션에 고정 비교와 지원 가용률·실패/제약을 인계하고 다음 개선 가설을 결정'}
full=read(H/'runs/full_coverage_verification_v1/verification.json')
assert full['status']=='PASS' and read(H/'verification_historical4_features.json')['status']=='PASS'
assert read(H/'runs/historical4_verification_v1/verification.json')['status']=='PASS'
assert read(H/'browser_final_full_verification.json')['status']=='PASS'
historical=read(H/'runs/historical4_confirm_v1/results.json')
summary.update({'phase':'ai100_complete_scope_fixed_policy','metrics_scope':'Initial125 primary retained unchanged; separate historical exposed4 confirmation; pooled totals descriptive only',
 'quality_scope':{'originals':100,'clips':129,'initial_primary_originals':96,'initial_primary_clips':125,'train_originals':77,'train_clips':106,'validation_originals':19,'validation_clips':19,'historical_confirmation_originals':4,'historical_confirmation_clips':4,'remaining_excluded_clips':0,'clip_quality_failures':0,'historical_test4_independent':False,'official_final6_registry':'unknown; no disjointness guarantee; no separate official final dataset opened'},
 'historical4_metrics':{mask:{method:{'micro':v['micro'],'short_reference_count':v['short_reference_count'],'short_missed':v['short_missed'],'eligible_samples':v['eligible_samples']} for method,v in scopes['historical_exposed_confirmation'].items()} for mask,scopes in historical.items()},
 'historical4_support_coverage':read(H/'runs/historical4_coverage_v1/summary.json')['historical_exposed_confirmation'],
 'combined_descriptive_metrics':full['combined_descriptive_metrics'],'full_descriptive_support_coverage':full['coverage'],
 'failure_history':{'initial_comparison_v1':'status IO WinError5 after82/125, raw failure/partial receipts preserved; not a model quality failure','same_policy_v2':'125 complete; boundedIOretry installed, observed retry count0; reader root cause unresolved','historical_confirmation':'4 complete with unchanged model/policy and no selection/training after125'},
 'next_action':'100원본·129클립 전체 고정 비교 인계를 조율 세션에 전달; 후속 개선은 별도 사전 가설·예산으로 결정'})
summary['features']['array_validation_total']=129
dump(H/'summary.json',summary)
paths=[p for p in H.rglob('*') if p.is_file() and p.suffix in ('.py','.md','.svg','.html','.json') and p.name not in ('artifact_manifest.json','live_status.json','handoff.json') and not set(p.parts)&{'pipeline_v1','pipeline_v2','runtime','__pycache__'}]
manifest={'at':now,'jira':'S15P31E109-200','files':[{'path':p.relative_to(R).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(paths)],'feature_payload_manifest':'runs/feature_verification_v1/feature_manifest.json','scope':'Exclude mutable live status, active pipeline receipt and self; NPZ payload hashes in feature manifest'}
dump(H/'artifact_manifest.json',manifest)
dump(H/'handoff.json',{'at':now,'jira':'S15P31E109-200','round_status':'VERIFIED','summary_path':(H/'summary.json').relative_to(R).as_posix(),'summary_sha256':sha(H/'summary.json'),'report_path':(H/'method_report.html').relative_to(R).as_posix(),'report_sha256':sha(H/'method_report.html'),'artifact_manifest_sha256':sha(H/'artifact_manifest.json'),'promotion_allowed':False,'research_status':'active','test4_in_quality':True,'initial125_and_historical4_separate':True,'tested_clips':129,'tested_originals':100,'remaining_exclusions':0,'local_uncommitted':True,'next_action':summary['next_action']})
dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now,'role':'model_research','phase':'ai100_complete_scope_verified','state':'ROUND_VERIFIED','current_action':'100원본·129클립 전체 확인 완료: 초기125 주 비교와 과거노출4 재사용 확인을 분리 검증했습니다.','run_id':'frozen_compare_v2 + historical4_confirm_v1','progress':{'completed':129,'total':129,'unit':'전체 확인 클립'},'latest_result':{'initial125_strict_3s':{m:v['micro']['3'] for m,v in results['strict']['all_development'].items()},'historical4_strict_3s':{m:v['micro']['3'] for m,v in historical['strict']['historical_exposed_confirmation'].items()},'initial125_strict_support':coverage['all_development']['masks']['strict'],'full_scope':full['coverage'],'training':False,'promotion_allowed':False},'evidence_paths':['summary.json','handoff.json','method_report.html','runs/result_verification_v1/verification.json','runs/historical4_verification_v1/verification.json','runs/full_coverage_verification_v1/verification.json'],'next_action':summary['next_action'],'limitations':['전체 미검수 AI 참조','과거노출4는 독립holdout 아님;125와분리','공식 최종6 목록 미확인','작은개발F차이와P/FP교환;통계적개선·운영채택 주장 없음','신규64는 로컬 미공유·Git push 없음']})
print(json.dumps({'status':'VERIFIED','metrics':summary['metrics']['strict']['all_development'],'ceiling':coverage['all_development']['masks']['strict']},indent=2))
