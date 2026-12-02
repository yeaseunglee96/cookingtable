"""Immutable separate manifest/handoff for the finite1170D study."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent;R=H.parents[2]
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
paths=[p for n in ['full_mobile_union_v1','full_mobile_union_verification_v1'] for p in (H/'runs'/n).rglob('*') if p.is_file()]
paths += [H/n for n in ['full_mobile_union.py','full_mobile_union_freeze.json','verify_full_mobile_union.py','report_full_mobile_union.py','package_full_mobile_union.py','write_full_mobile_walkthrough.py','full_mobile_union_report.md','full_mobile_union_report.html','browser_full_mobile_union_verification.json','full_mobile_code_reading_verification.json']]
paths.append(R/'tools/code_reader/lessons/S15P31E109-200.json')
put(H/'full_mobile_union_artifact_manifest.json',[{'path':p.relative_to(R).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(paths)])
put(H/'full_mobile_union_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'FINITE_HYPOTHESIS_FAILED_VERIFIED_RESEARCH_CONTINUES','jira':'S15P31E109-200','MR':'https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/96','prefit_source_commit':'6ebf1f94398311b4aa183a7d35166d9921ffbc79','feasible':0,'policies':15,'selected':None,'three_family_policy_count':45,'operational_adoption':False,'raw_previous_runs_preserved':True,'actual_train':'88clips71originals38374rows;assigned106/77','checks':'features125,masks250,targets125,norm3,CPUreplay375,Hungarian855;strict0/0;desktop/mobile2DOM;walkthrough8hash+GET PASS','paid_calls':0,'human_review_flags_changed':False,'historical4_optimization':False,'next_hypothesis':'Local temporal persistence of existing18D candidate scores; not yet frozen/run','limitations':['unreviewed AI reference only','repeated validation19 exposure','best observed F1 is not a selected model','no new all125 evaluation because selection failed','no independent final/generalization claim']})
print('PACKAGED_FULL_MOBILE',len(paths))
