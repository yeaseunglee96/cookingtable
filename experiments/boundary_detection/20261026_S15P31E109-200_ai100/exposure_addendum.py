"""Additive exposure corrections; historical protocols/results stay immutable."""
import json, hashlib, subprocess
from pathlib import Path
from datetime import datetime, timezone
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p)
old=R/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50'
paths=[old/'README.md',old/'reports/worker2.md',old/'runs/ai50_fixed400_v1/selection.json',old/'runs/ai50_fixed400_v1/test_results.json']
evidence=[]
for p in paths:
 rel=p.relative_to(R).as_posix();commit=subprocess.run(['git','log','-1','--format=%H','--',rel],cwd=R,capture_output=True,text=True,check=True).stdout.strip()
 blob=subprocess.run(['git','rev-parse','HEAD:'+rel],cwd=R,capture_output=True,text=True)
 evidence.append({'path':rel,'sha256':sha(p),'bytes':p.stat().st_size,'last_commit':commit or None,'head_blob':blob.stdout.strip() if blob.returncode==0 else None,'contents_read_this_audit':p.suffix=='.md'})
rows=read(H/'runs/allocation_v2/allocation.json');oldids={x['id'] for x in read(old/'data/dataset.json')['videos']};oldoriginals={x['original_sha256'] for x in rows if x['clip_sha256'] in oldids}
newclips=[x for x in rows if x['clip_sha256'] not in oldids];neworig={x['original_sha256'] for x in newclips};newonly=neworig-oldoriginals
correction={'at':datetime.now(timezone.utc).isoformat(),'jira':'S15P31E109-200','schema':'exposure-correction-v1',
 'historical_test4':{'finding':'Task128 performed test4 evaluation after frozen validation selection and published results. Task193 did not newly evaluate those four. Current test4 selection exclusion does not imply historical non-exposure. Do not claim an independent holdout.',
 'evidence':evidence,'new_test_metric_values_read':False},
 'new_clip_vs_original_correction':{'fresh_clips':64,'distinct_originals_in_fresh_clips':len(neworig),'originals_absent_from_ai50':len(newonly),'already_ai50_originals_with_additional_clips':sorted(neworig&oldoriginals),
 'by_split':{s:{'fresh_clips':sum(x['allocation']==s for x in newclips),'originals_absent_from_ai50':len({x['original_sha256'] for x in newclips if x['allocation']==s}-oldoriginals),'all_originals_in_fresh_clips':len({x['original_sha256'] for x in newclips if x['allocation']==s})} for s in ['train','validation','test']},
 'correction':'64 new clips span52 originals:50 newly added originals plus2 previously known train originals. Earlier 64clips/50originals shorthand counted added originals only; no group leakage introduced.'},
 'allocation_v1_failure':{'phase':'allocation summary before any quality/feature compute','cause':'filtered null prior_ai50_split using a display string new_to_ai50, producing an empty list; max() raised ValueError','corrective_action':'allocation_v2 identifies membership by exact clip id against original AI50 dataset; failed v1 directory preserved'},
 'final6':{'registry':'unknown','disjointness_guaranteed':False,'usage':'AI100 development comparison only, never official final evaluation; no separate final dataset opened'},
 'exposure_limit':'Flora output filenames establish some prior inference exposure; no-result clips are not established fresh. Annotation generation itself exposed all inputs to an AI provider. Historical result content and model-selection influence beyond documented records not exhaustively established.'}
dump(H/'exposure_ledger_addendum.json',correction)
dump(H/'runs/allocation_v1/failure.json',correction['allocation_v1_failure'])
previous=H.with_name('20261026_S15P31E109-193_reviewed_resume')
dump(previous/'exposure_and_scope_transition_addendum.json',{'at':correction['at'],'historical_test4':correction['historical_test4'],'next_task':'S15P31E109-200','next_root':str(H.relative_to(R)).replace('\\','/'),
 'scope':'User requested AI100 testing; old human16/video8 rounds preserved. No further human16 fitting. Task193 not marked done. R3D pilot showed no improvement; no promotion.',
 'reports':['method_report.html','case_report.html','video_report.html'],'verification':['browser_verification_followup.json','verification_video_features.json','runs/input_pairing_verification_v1/verification.json'],
 'historical_protocols_unchanged':True})
status=read(previous/'live_status.json');status.update({'updated_at':correction['at'],'phase':'ai100_scope_transition','state':'HANDED_OFF_TO_AI100','current_action':'사람 검수16편·영상8편 실험을 보존하고 사용자 지시에 따라 AI100 개발 비교로 전환했습니다.','next_action':'S15P31E109-200 입력·노출 감사와 신규 특성 추출','scope_transition_evidence':'exposure_and_scope_transition_addendum.json'})
dump(previous/'live_status.json',status)
print(json.dumps(correction['new_clip_vs_original_correction'],indent=2))
