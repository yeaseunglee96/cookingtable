"""Finalize this bounded round without modifying historical run receipts."""
from datetime import datetime,timezone
import csv
import json
from pathlib import Path
import hashlib

H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert read(H/'verification.json')['status']=='PASS'
assert read(H/'verification_paper.json')['status']=='PASS'
assert read(H/'synthetic_rtp_verification.json')['status']=='PASS'
assert read(H/'browser_verification.json')['status']=='PASS'
rel=str(H.relative_to(R)).replace('\\','/')
row=['20261026_S15P31E109-193_reviewed_resume','experiment','boundary_detection',rel,'검수 개발16편 재개·그룹분리 보정/학습 및 논문 TSM 보충','completed','human_reviewed_personal',rel+'/method_report.html','20261026_S15P31E109-193_human_dev','개발내부 F1 50.265→52.228%;TP+21/FP+31;precision미세감소;개별reviewed302구간;최종봉인/승격없음;로컬미커밋']
with (H/'index_row.csv').open('w',encoding='utf-8',newline='') as f:csv.writer(f).writerow(row)
paths=['method_report.md','method_report.html','report.md','report.html','summary_paper.json','summary.json','verification.json','verification_paper.json','synthetic_rtp_verification.json','browser_verification.json',
       'artifact_manifest.json','artifact_manifest_paper.json','fold_summary.json','paper_candidates.json','runs/paper_rescue_v1/protocol.json','runs/paper_rescue_v1/results.json','runs/paper_rescue_v1/completion.json','index_row.csv']
obj={'event_id':'reviewed-resume-round-handoff-20261026','occurred_at':datetime.now(timezone.utc).isoformat(),'producer_thread':None,'producer_thread_reason':'not exposed to this session environment',
 'jira_key':'S15P31E109-193','kind':'bounded_round_handoff','run_id':'paper_rescue_v1','attempt_id':'attempt001',
 'code_identity':{p.name:sha(p) for p in [H/'run.py',H/'train_heads.py',H/'paper_phase.py',H/'rescue_phase.py']},
 'artifact_path':rel+'/method_report.html','artifact_sha256':sha(H/'method_report.html'),
 'observed':{'baseline_F1':.5026455026455027,'rescue_F1':.5222772277227723,'tp_delta':21,'fp_delta':31,'precision_delta':-.0000407597619629,'round_status':'COMPLETE','promotion_allowed':False},
 'interpretation':'development internal recall/F1 increase only; earlier calibration and2supervised heads failed to improve; no final generalization claim',
 'validation_scope':'source-reviewed masks/feature lineage; frozen TCN CUDA replay; group-CV; independent matching and signal checks; DOM exact430/1440 with injected generated HTML, not native navigation; originals8 SHA and8pointer-only',
 'open_question':'source identity and FP/FN visual causes; final evaluation remains sealed','recipient_role':['git_jira','spring_db'],
 'artifacts':{p:sha(H/p) for p in paths},'source_manifest_count':len(read(H/'artifact_manifest_paper.json')),
 'remaining':['independent generalization','full video decode/RTF','complete-run recovery','new FP/FN visual inspection','Git sharing not authorized in this round'],
 'ui_qa_limitations':read(H/'browser_verification.json')['limitations'],
 'local_uncommitted':True,'remote_shared':False,'research_finished':False}
(H/'handoff.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
print('HANDOFF',sha(H/'handoff.json'))
