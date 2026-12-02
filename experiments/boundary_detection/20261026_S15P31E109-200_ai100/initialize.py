"""Initialize AI100 metadata audit, without fitting or evaluating held-out references."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
source=R/'data/ai_training_100_20261021/manifest.json';m=read(source)
assert len(m['sources'])==100 and len(m['clips'])==129 and all(c.get('human_reviewed') is False for c in m['clips'])
out=H/'runs/input_audit_v1';out.mkdir(parents=True,exist_ok=False)
now=datetime.now(timezone.utc).isoformat()
dump(out/'protocol.json',{'schema_version':'1.0','method_metadata_version':'1.0','at':now,'jira':'S15P31E109-200','phase':'input_metadata_audit',
 'source_manifest':str(source.relative_to(R)).replace('\\','/'),'source_manifest_sha256':sha(source),'sources':100,'clips':129,'manifest_human_reviewed_true':0,
 'authorization':'2026-10-26 new user explicitly requested model improvement tests on AI100; delivered through coordinator',
 'reference_status':'unreviewed_ai_only','human_reference_promotion':False,'checkbox_changes_allowed':False,
 'scope':'latest root manifest only, never glob historical excluded clips; boundary-supervision closed guards; original/source-group identities; priorAI50/train/validation/test4/final overlaps; media/cache identity and sizes',
 'sealed_policy':'no training/selection/inference on prior sealed test or final before overlap and exposure audit; reading split/OID metadata only',
 'training_started':False,'evaluation_started':False,'paid_calls':0,'bulk_media_downloads':0,
 'previous_scope':{'jira':'S15P31E109-193','root':'experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume','state':'completed bounded rounds preserved; RFS16plan not implemented/fitted'}})
dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now,'role':'model_research','phase':'ai100_input_audit','state':'PREPARING_INPUTS',
 'current_action':'최신 manifest의100원본·129클립과 미검수AI 상태 확인. closed guard·기존분할/노출·원본·캐시 가용량을 감사 중',
 'run_id':'input_audit_v1','progress':{'completed':0,'total':129,'unit':'클립 메타데이터 감사'},
 'latest_result':{'manifest_sources':100,'manifest_clips':129,'manifest_human_reviewed_true':0,'training_started':False,'evaluation_started':False,'availability':'미확인'},
 'evidence_paths':['runs/input_audit_v1/protocol.json'],'next_action':'정확한OID·AI참조·guard·기존test4/최종겹침·feature cache/필요GB를 대조한 뒤 실행범위 고정',
 'limitations':['명시적으로 요청된 미검수AI 참조 평가이며 사람정답 아님','100편 실행·전체 학습·평가를 시작한 상태 아님','기존 봉인/노출 확인 전 전체를 선택·학습에 투입하지 않음','보고서 method_report.html은 아직 생성 전']})
print('AI100_INITIALIZED',sha(source))
