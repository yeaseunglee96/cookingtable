"""Append a failed-round handoff without rewriting completed129 evidence."""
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
verify=read(H/'runs/short_linear_verification_v1/verification.json');assert verify['status']=='PASS'
assert read(H/'browser_short_linear_verification.json')['status']=='PASS'
selection=read(H/'runs/short_linear_v1/selection_freeze.json');assert selection['selected'] is None
table=read(H/'runs/short_linear_v1/validation_candidates.json');best=max(table,key=lambda x:x['validation_micro']['3']['f1']);now=datetime.now(timezone.utc).isoformat()
summary={'at':now,'jira':'S15P31E109-200','run':'short_linear_v1','round_status':'VERIFIED_HYPOTHESIS_NOT_ACCEPTED','selected':None,'baseline_fallback':'frozen MobileNet','reference_status':'unreviewed_ai_only','source_commit':'f690a22b0fd24c0eac466bc5fce0928fdf5bc5c8','fit_originals':77,'fit_clips':106,'validation_originals':19,'validation_clips':19,'fit_rows':38374,'models':3,'policies':15,'feasible':0,'baseline_validation':selection['baseline_validation'],'best_observed_but_not_selected':best,'coverage':verify['coverage'],'verification_path':'runs/short_linear_verification_v1/verification.json','report':'short_linear_report.html','historical4_feature_target_score_clips':0,'paid_calls':0,'promotion_allowed':False,'next_hypothesis_proposal':'A trained standalone score may complement fixed Mobile predictions; if pursued, preregister a new run and preserve this failed family; never widen this run.'}
dump(H/'short_linear_summary.json',summary)
paths=[H/p for p in ['short_linear.py','short_linear_freeze.json','short_linear_scope_addendum.json','verify_short_linear.py','short_linear_report.md','short_linear_report.html','figures/short_linear_flow.svg','short_linear_summary.json','browser_short_linear_verification.json']]+list((H/'runs/short_linear_v1').rglob('*'))+list((H/'runs/short_linear_verification_v1').rglob('*'))
dump(H/'short_linear_artifact_manifest.json',{'at':now,'run':'short_linear_v1','files':[{'path':p.relative_to(R).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in paths if p.is_file()],'parent129_results_unchanged':sha(H/'runs/frozen_compare_v2/results.json')==read(H/'short_linear_freeze.json')['baseline125_results_sha256']})
dump(H/'short_linear_handoff.json',{'at':now,'jira':'S15P31E109-200','round_status':summary['round_status'],'summary_sha256':sha(H/'short_linear_summary.json'),'report_sha256':sha(H/'short_linear_report.html'),'manifest_sha256':sha(H/'short_linear_artifact_manifest.json'),'source_commit':summary['source_commit'],'reference_status':'unreviewed_ai_only','promotion_allowed':False,'scope':'Failed finite family preserved separately from initial129 evidence; no historic4 optimization'})
dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now,'role':'model_research','phase':'short_linear_round_verified','state':'ROUND_VERIFIED','current_action':'18차원 분류기3개/15정책 검산 완료: 동시 P/R 조건충족0개로 기존 Mobile 유지','run_id':'short_linear_v1','progress':{'completed':15,'total':15,'unit':'검증 정책'},'latest_result':{'feasible':0,'fallback':'frozen MobileNet','best_observed_not_selected':best,'historical4_optimized':False,'promotion_allowed':False},'evidence_paths':['short_linear_summary.json','short_linear_handoff.json','short_linear_report.html','runs/short_linear_verification_v1/verification.json'],'next_action':'실패 포함 결과를 MR96에 보존하고 별도 사전 고정 결합 가설 검토','limitations':['반복노출 AI개발참조','최대F1정책도정밀도감소로미선택','지원범위변경은별도감도','운영채택0']})
print('SHORT_LINEAR_FINALIZED',sha(H/'short_linear_handoff.json'))
