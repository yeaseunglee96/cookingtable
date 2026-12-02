"""Verified finite union-round handoff, preserving all earlier run evidence."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,time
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
v=read(H/'runs/linear_union_verification_v1/verification.json');assert v['status']=='PASS' and read(H/'browser_linear_union_verification_v2.json')['status']=='PASS';account=read(H/'runs/linear_union_accounting_v1/summary.json');assert account['status']=='PASS'
now=datetime.now(timezone.utc).isoformat();r=read(H/'runs/linear_union_v1/results.json');b=read(H/'runs/frozen_compare_v2/results.json')['strict'];selection=read(H/'runs/linear_union_v1/selection_freeze.json')
summary={'at':now,'jira':'S15P31E109-200','run':'linear_union_v1','round_status':'VERIFIED_DEVELOPMENT_TRADEOFF','source_commit':'b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039','selected':selection['selected'],'policies':15,'feasible':v['feasible'],'cumulative_two_family_policies':30,'metrics':{s:{'baseline':b[s]['mobile']['micro'],'union':x['micro'],'short_reference_count':x['short_reference_count'],'short_missed':x['short_missed']} for s,x in r.items()},'accounting':account['totals'],'primary_support_samples':17604,'all_samples':67277,'point_valid_references':5008,'relaxed_3s_recall_ceiling':2546/5008,'scope':'Same125 common support,validation19 repeated development selection; all125 precision drops; no independent improvement or deployment claim','historical4_feature_target_score_clips':0,'new_training':False,'paid_calls':0,'promotion_allowed':False,'next_action':'Train-only12-case shortlist from exact matching accounting; observe real frames before semantic hypothesis, do not change any review flag or current policy.'}
dump(H/'linear_union_summary.json',summary)
paths=[H/p for p in ['linear_union.py','linear_union_freeze.json','verify_linear_union.py','diagnose_linear_union.py','linear_union_report.md','linear_union_report.html','figures/linear_union_flow.svg','linear_union_summary.json','browser_linear_union_verification_v2.json']]
for d in ['linear_union_v1','linear_union_verification_v1','linear_union_accounting_v1']:paths.extend((H/'runs'/d).rglob('*'))
dump(H/'linear_union_artifact_manifest.json',{'at':now,'files':[{'path':p.relative_to(R).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in paths if p.is_file()],'parent125_sha_unchanged':sha(H/'runs/frozen_compare_v2/results.json')==read(H/'linear_union_freeze.json')['baseline_results_sha256']})
dump(H/'linear_union_handoff.json',{'at':now,'jira':'S15P31E109-200','round_status':summary['round_status'],'summary_sha256':sha(H/'linear_union_summary.json'),'report_sha256':sha(H/'linear_union_report.html'),'artifact_manifest_sha256':sha(H/'linear_union_artifact_manifest.json'),'reference_status':'unreviewed_ai_only','promotion_allowed':False,'source_commit':summary['source_commit']})
old=read(H/'index_row_proposal.json');old.update({'title':'AI100 고정 비교·18D 실패·학습score 결합 tradeoff','status':'in_progress','report_path':'experiments/boundary_detection/20261026_S15P31E109-200_ai100/linear_union_report.html','notes':'S15P31E109-200;MR!96/의존!95;고정129/100원결과보존;단독18D0/15조건실패·Mobilefallback;별도결합6/15조건충족(val19F34.34→36.56/P57.72→58.05/R24.44→26.68);전체125F34.72→35.97/P63.58→63.06·순TP+64/FP+53;common26.166%/완화3s상한50.839%;누적두가족30정책·반복개발선택·과거4최적화제외·AI참조/paid0/운영미채택;추가117 중66매칭51미매칭+기존2매칭변경;공유index는조율통합용'})
dump(H/'index_row_update_union.json',old)
dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now,'role':'model_research','phase':'linear_union_round_verified','state':'ROUND_VERIFIED','current_action':'15결합 중6개 검증조건충족·전체125정밀도감소를 함께 검산,원예측보존117추가후보 회계확인 완료','run_id':'linear_union_v1','progress':{'completed':15,'total':15,'unit':'결합 정책'},'latest_result':{'selected':selection['selected'],'all125':r['all_development']['micro']['3'],'accounting':account['totals']['all_development'],'historical4_optimized':False,'promotion_allowed':False},'evidence_paths':['linear_union_summary.json','linear_union_handoff.json','linear_union_report.html','runs/linear_union_verification_v1/verification.json','runs/linear_union_accounting_v1/summary.json'],'next_action':summary['next_action'],'limitations':['반복노출AI개발선택','전체125 P감소·운영미채택','신규가설전train-only사례관찰필요','공식final6registryunknown']})
print('UNION_FINALIZED',sha(H/'linear_union_handoff.json'))
