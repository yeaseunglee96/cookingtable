"""Freeze allocation and documented exposure before AI100 quality measurements."""
from collections import Counter, defaultdict
from pathlib import Path
import json, hashlib
from datetime import datetime, timezone
H=Path(__file__).resolve().parent; R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p)
def main():
 out=H/'runs/allocation_v2';out.mkdir(exist_ok=False)
 clips=read(H/'runs/input_audit_v1/clips.json')
 old=R/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50'
 prior=read(old/'data/dataset.json');oldmap={x['id']:x for x in prior['videos']}
 groups=defaultdict(set)
 for x in prior['videos']:groups[x['source_group']].add(x['split'])
 assert all(len(v)==1 for v in groups.values())
 flora=R.parent/'local-data/flora-test-20261023/S15P31E109-182/received/runs'
 # Read filenames only: no historical predictions or test boundary values.
 flora_paths=list(flora.rglob('result.json')) if flora.exists() else []
 flora_ids={p.parent.name for p in flora_paths}
 report=R/'experiments/boundary_detection/20261023_S15P31E109-187_flora_gemini_report'
 rows=[]
 for c in clips:
  id=c['clip_sha256'];g=c['source_group'];s=next(iter(groups[g]))
  if id in oldmap:assert oldmap[id]['split']==s
  rows.append({**c,'allocation':s,'original_split':s,
   'exposure':{'ai50_feature_cache':id in oldmap,'ai50_model_fitting':id in oldmap and s=='train',
    'ai50_selection':id in oldmap and s=='validation','ai50_public_final_evaluation':id in oldmap and s=='test',
    'flora_result_file_present':id in flora_ids,
    'flora_path_evidence':[str(p.relative_to(R.parent)).replace('\\','/') for p in flora_paths if p.parent.name==id],
    'ai_reference_generation':True,'independent_holdout_claim':False,
    'other_exposure':'not exhaustively known; absence of a result filename is not proof of non-exposure'}})
 originals={s:{x['original_sha256'] for x in rows if x['allocation']==s} for s in ('train','validation','test')}
 for a in originals:
  for b in originals:
   if a!=b:assert originals[a].isdisjoint(originals[b])
 stats={s:{'clips':sum(x['allocation']==s for x in rows),'originals':len(originals[s]),
   'duration_s':sum(x['duration_s'] for x in rows if x['allocation']==s)} for s in originals}
 assert {k:(v['clips'],v['originals']) for k,v in stats.items()}=={'train':(106,77),'validation':(19,19),'test':(4,4)}
 new=[x for x in rows if x['clip_sha256'] not in oldmap]
 summary={'at':datetime.now(timezone.utc).isoformat(),'jira':'S15P31E109-200','stats':stats,
  'existing_source_group_allocation':{g:list(v)[0] for g,v in groups.items()},
  'new_clips':len(new),'new_originals':len({x['original_sha256'] for x in new}),
  'new_allocation':{s:{'clips':sum(x['allocation']==s for x in new),'originals':len({x['original_sha256'] for x in new if x['allocation']==s})} for s in originals},
  'fresh_feature_duration_s':sum(x['duration_s'] for x in new),'max_fresh_clip_s':max(x['duration_s'] for x in new),
  'flora_result_filename_overlap':{'all_clips':sum(x['exposure']['flora_result_file_present'] for x in rows),'new_clips':sum(x['exposure']['flora_result_file_present'] for x in new)},
  'prior_test_exposure_correction':{'evidence':[str((old/'README.md').relative_to(R)),str((old/'reports/worker2.md').relative_to(R))],
    'finding':'AI50 test4 evaluated and published in Task128. Not evaluated anew by Task193. Historical sealed terminology did not establish a fresh holdout.'},
  'project_final6_registry':'not located in repository docs; membership unknown; do not claim disjointness or open any separate final dataset',
  'source_group_limit':'broad collection/playlist groups, not verified independent kitchen/uploader groups; no group-level generalization claim',
  'reference':'7735 segments explicitly reviewed:false; unreviewed AI references only; keep original flags/labels/masks immutable',
  'provenance_inputs':{'inventory_sha256':sha(H/'runs/input_audit_v1/clips.json'),'ai50_dataset_sha256':sha(old/'data/dataset.json'),'source_sha256':sha(Path(__file__))}}
 dump(out/'allocation.json',rows);dump(out/'summary.json',summary)
 protocol={'at':summary['at'],'jira':'S15P31E109-200','allocation_sha256':sha(out/'allocation.json'),
  'allocation':'Preserve all historical source-group assignments; train106clips/77originals, validation19/19, historical exposed test4/4',
  'initial_comparison':'Frozen difference TCN and frozen MobileNet verifier from Task193; fixed RTP-inspired additive rescue width2 delta0.02 NMS3 from human-development work. No AI100 score-dependent adjustment.',
  'fit':'none in initial comparison; later training requires a new prefit protocol; test4 never for fitting, normalization or selection',
  'evaluation':'Maximum-cardinality one-to-one matching at 1/3/5s; primary3s for continuity with193; per-original and split totals, FP per eligible minute and short-segment misses. Never human accuracy.',
  'mask':'Apply closed unknown intervals from boundary-supervision.json to point predictions, reference candidates and full feature/context supports. Exclude unsupported context. Report masked and retained denominators.',
  'quality_order':'First train/validation descriptive comparison only; freeze implementation and all policies before separate historical test4 confirmation. All129 inventory,125 initial quality,4 temporarily withheld. No final6 access.',
  'feature_budget':'Reuse immutable65 exact caches; decode/encode only64 missing clips once after <=2 non-test prefix parity/feasibility smokes. Existing official cached MobileNet weights only, FP32 CUDA embedding, batch64, max2 CPU decoder threads. No APIs, downloads or paid compute.',
  'resource_stop':'Stop at clip boundaries if STOP exists; stop on mismatch/failure; preserve failed receipts; wall estimate only after measured prefix smoke. Do not overwrite existing runs/cache.',
  'new_feature_semantics':'Same 1Hz first-frame integer bucket, actual relative PTS, RGB letterbox224, ImageNet normalization, 576 embedding/45 difference and support intervals as AI50. CUDA decode only if prefix parity; otherwise exact software path.',
  'code_hash':sha(Path(__file__)),'training_started':False,'quality_started':False}
 dump(out/'protocol.json',protocol)
 status={'schema_version':'1.0','updated_at':summary['at'],'role':'model_research','phase':'ai100_allocation_frozen','state':'PREPARING_INPUTS',
  'current_action':'입력 신원과 기존 분할을 고정했습니다. 신규 64클립 특성 추출의 동일성·자원 스모크를 준비합니다.',
  'run_id':'allocation_v2','progress':{'completed':129,'total':129,'unit':'입력 감사 클립'},
  'latest_result':{'originals':100,'clips':129,'cached_features':65,'new_features_needed':64,'download_bytes':0,'quality_started':False},
  'evidence_paths':['runs/allocation_v2/protocol.json','runs/allocation_v2/summary.json','runs/input_audit_v1/completion.json'],
  'next_action':'기존 추출기와 동일한 RGB·PTS·특성 스모크 후 신규64개만 추출',
  'limitations':['전체 라벨 미검수 AI 참조','과거 test4는 이미 공개 평가됨; 이번 학습·선택에서 제외','새50원본도 독립 미노출이라고 주장하지 않음','명세서 최종6 목록 미확인, 독립성 주장 불가']}
 dump(H/'live_status.json',status)
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
