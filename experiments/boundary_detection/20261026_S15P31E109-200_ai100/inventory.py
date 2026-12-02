"""Latest-manifest-only identity/reference/split/availability audit. No inference."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

H=Path(__file__).resolve().parent;R=H.parents[2];DATA=R/'data/ai_training_100_20261021';OUT=H/'runs/input_audit_v1'
AI50=R/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50'
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for c in iter(lambda:f.read(1048576),b''):h.update(c)
 return h.hexdigest()
def dump(p,o):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8');t.replace(p)
def identity(path,expected=None,verify=True):
 if not path.exists():return {'state':'missing','path':str(path),'bytes':None,'sha256':None,'lfs_oid':None,'required_bytes':None}
 n=path.stat().st_size
 if n<300:
  raw=path.read_bytes()
  if raw.startswith(b'version https://git-lfs.github.com/spec/v1'):
   oid=re.search(rb'oid sha256:([0-9a-f]+)',raw).group(1).decode();size=int(re.search(rb'size (\d+)',raw).group(1))
   if expected:assert oid==expected
   return {'state':'lfs_pointer','path':str(path),'bytes':n,'sha256':None,'lfs_oid':oid,'required_bytes':size}
 digest=sha(path) if verify else None
 if expected and verify:assert digest==expected,(str(path),digest,expected)
 return {'state':'file_verified' if verify else'file_unhashed','path':str(path),'bytes':n,'sha256':digest,'lfs_oid':None,'required_bytes':n}

def main():
 m=read(DATA/'manifest.json');sup=read(DATA/'boundary-supervision.json');old=read(AI50/'data/dataset.json')
 assert len(m['sources'])==100 and len(m['clips'])==129
 assert len({s['source_identity'] for s in m['sources']})==len({s['original_sha256'] for s in m['sources']})==100
 assert len({c['clip_sha256'] for c in m['clips']})==129
 assert all(c['human_reviewed'] is False for c in m['clips'])
 assert sup['human_reviewed'] is False and sup['guard_radius_s']==1 and sup['sampling_fps']==1
 sm={c['clip_sha256']:c for c in sup['clips']};assert set(sm)=={c['clip_sha256'] for c in m['clips']}
 oldmap={v['clip_sha256']:v for v in old['videos']}
 oldoriginals=defaultdict(set)
 for v in old['videos']:oldoriginals[v['split']].add(v['original_sha256'])
 for a in oldoriginals:
  for b in oldoriginals:
   if a!=b:assert oldoriginals[a].isdisjoint(oldoriginals[b])
 gitcommon=Path(subprocess.check_output(['git','rev-parse','--git-common-dir'],cwd=R,text=True).strip())
 if not gitcommon.is_absolute():gitcommon=R/gitcommon
 # Enumerate filenames only to locate exact current-manifest hashes; never add globbed historical clips to inputs.
 external=R.parent/'local-data';index=defaultdict(list)
 if external.exists():
  p=subprocess.run(['rg','--files','--hidden','--no-ignore',str(external),'-g','*.mp4'],capture_output=True,text=True,encoding='utf-8',errors='replace')
  for s in p.stdout.splitlines():
   for digest in re.findall(r'[0-9a-f]{64}',s):index[digest].append(Path(s))
 input_ident={'manifest_sha256':sha(DATA/'manifest.json'),'boundary_supervision_sha256':sha(DATA/'boundary-supervision.json'),
  'readme_sha256':sha(DATA/'README.md'),'prior_ai50_dataset_sha256':sha(AI50/'data/dataset.json'),'source_sha256':sha(Path(__file__))}
 dump(OUT/'identity_sources.json',input_ident)
 records=[];flags=Counter();failures=[]
 for n,c in enumerate(m['clips']):
  id=c['clip_sha256'];guard=sm[id];project_path=DATA/c['project'];label_path=DATA/c['labels'];project=read(project_path)
  assert sha(project_path)==guard['project_sha256'] and sha(label_path)==guard['labels_sha256']
  assert project['sha256']==id
  assert project.get('completed') is False and project.get('author','')==''
  for s in project['segments']:
   flags['true' if s.get('reviewed') is True else'false' if s.get('reviewed') is False else'missing']+=1
  with label_path.open(encoding='utf-8-sig',newline='') as f:
   reader=csv.DictReader(f);assert reader.fieldnames==['start_s','end_s','label'];segment_count=sum(1 for _ in reader)
  assert segment_count==len(project['segments'])
  unknown=guard['unknown_boundary_intervals_closed_s'];duration=float(c['duration_s'])
  assert all(0<=a<=b<=duration+1e-6 for a,b in unknown)
  # Sealed prior test labels are only hash/flag/count audited: no boundary values or images used.
  prior=oldmap.get(id);prior_split=prior['split'] if prior else None
  sealed=c['original_sha256'] in oldoriginals['test']
  supervision_summary={'closed_guard_count':len(unknown),'guard_radius_s':1.,'reference_value_scope':'metadata_only_no_boundary_read' if sealed else'not_yet_evaluated'}
  media=identity(DATA/c['video'],id)
  candidates=[]
  if prior:candidates.append(AI50/prior['media_path'])
  candidates.append(gitcommon/'lfs/objects'/id[:2]/id[2:4]/id)
  candidates+=index.get(id,[])
  alt=[];usable=media if media['state']=='file_verified' else None
  if usable is None:
   for path in candidates:
    if path==DATA/c['video'] or not path.exists():continue
    item=identity(path,id);alt.append(item)
    if item['state']=='file_verified':usable=item;break
  feature=None
  if prior:
   # Existing sealed test cache is stat/hash-only; do not open arrays/predictions.
   feature=identity(AI50/prior['feature_path'],prior['feature_sha256'])
  rec={'clip_sha256':id,'original_sha256':c['original_sha256'],'source_key':c['source_key'],'source_group':c['source_group'],'source_group_recorded':c.get('source_group_recorded'),
   'source_url':c['source_url'],'original_time_offset_s':c['original_time_offset_s'],'original_keep':c['original_keep'],'crop_xywh':c['crop_xywh'],'duration_s':duration,
   'video_path':str((DATA/c['video']).relative_to(R)).replace('\\','/'),'labels_path':str(label_path.relative_to(R)).replace('\\','/'),'project_path':str(project_path.relative_to(R)).replace('\\','/'),
   'labels_sha256':guard['labels_sha256'],'project_sha256':guard['project_sha256'],'reference_status':'unreviewed_ai_only','manifest_human_reviewed':False,'segment_count':segment_count,
   'segment_review_flags':dict(Counter('true' if s.get('reviewed') is True else'false' if s.get('reviewed') is False else'missing' for s in project['segments'])),
   'prior_ai50_split':prior_split,'prior_ai50_original_split':next((s for s,ids in oldoriginals.items() if c['original_sha256'] in ids),None),'prior_sealed_test_original':sealed,
   'prior_boundary_mask_unchanged':prior['boundary_supervision']==guard if prior else None,
   'supervision_metadata':supervision_summary,'packaged_media':media,'alternate_exact_oid_media':alt,'usable_media':usable,'prior_ai50_feature_cache':feature}
  records.append(rec)
  if n%8==7 or n==128:
   dump(OUT/'inventory_progress.json',{'at':now(),'completed':n+1,'total':129,'unit':'current_manifest_clips','stage':'reference_identity_and_availability'})
   dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now(),'role':'model_research','phase':'ai100_input_audit','state':'PREPARING_INPUTS',
    'current_action':'최신129클립의 AI 라벨·closed guard 해시, 기존AI50/test4 중첩과 실제 파일·LFS·캐시를 대조 중','run_id':'input_audit_v1',
    'progress':{'completed':n+1,'total':129,'unit':'클립 메타데이터 감사'},'latest_result':{'manifest_sources':100,'manifest_clips':129,'usable_media_so_far':sum(r['usable_media'] is not None for r in records),'training_started':False,'evaluation_started':False},
    'evidence_paths':['runs/input_audit_v1/protocol.json','runs/input_audit_v1/inventory_progress.json'],'next_action':'봉인/기노출·필요GB와 가용 캐시를 집계한 뒤 baseline 실행범위 고정',
    'limitations':['미검수AI 참조를 사람정답으로 보지 않음','최신manifest 밖 과거제외clip은 입력에 추가하지 않음','과거test4 경계값·영상/예측·feature array는 열지 않음','전체학습/평가 아직 시작 전']})
  print('AI100_AUDIT',n+1,media['state'],'usable',usable is not None,flush=True)
 assert flags['true']==0 and flags['missing']==0,dict(flags)
 dump(OUT/'clips.json',records)
 split=Counter(r['prior_ai50_split'] or'new_to_ai50' for r in records)
 summary={'at':now(),'schema_version':'1.0','jira':'S15P31E109-200','source_count':100,'clip_count':129,'duration_s':sum(r['duration_s'] for r in records),
  'source_groups':dict(Counter(s['source_group'] for s in m['sources'])),'clip_groups':dict(Counter(r['source_group'] for r in records)),
  'segment_review_flags':dict(flags),'segment_count':sum(r['segment_count'] for r in records),'packaged_media_states':dict(Counter(r['packaged_media']['state'] for r in records)),
  'usable_media_count':sum(r['usable_media'] is not None for r in records),'usable_media_originals':len({r['original_sha256'] for r in records if r['usable_media'] is not None}),
  'required_media_bytes_total':sum(r['packaged_media']['required_bytes'] or 0 for r in records),
  'missing_usable_media_bytes':sum(r['packaged_media']['required_bytes'] or 0 for r in records if r['usable_media'] is None),
  'prior_ai50_clip_splits':dict(split),'prior_ai50_original_splits':{s:len(ids) for s,ids in oldoriginals.items()},
  'sealed_test_clip_count':sum(r['prior_sealed_test_original'] for r in records),'sealed_test_originals':sorted(oldoriginals['test']),
  'prior_ai50_feature_states':dict(Counter(r['prior_ai50_feature_cache']['state'] if r['prior_ai50_feature_cache'] else'not_in_prior_cache' for r in records)),
  'prior_guard_comparison':dict(Counter(str(r['prior_boundary_mask_unchanged']) for r in records)),
  'exposure_policy':'AI50train30originals/45clips andvalidation16 originals previously used in source193; test4originals sealed, metadata-only audit; additional50originals/64clips prior exposure beyond AI50 not yet audited',
  'project_final_evaluation_oid_registry':'not located yet; do not infer no-overlap from Dataset/manifest unassigned; final remains sealed',
  'training_started':False,'evaluation_started':False,'bulk_downloads':0,'paid_calls':0,'reference_status':'unreviewed_ai_only','identity_sources':input_ident}
 dump(OUT/'summary.json',summary)
 dump(OUT/'completion.json',{'at':now(),'status':'COMPLETE','phase':'identity_reference_availability_audit','split_exposure_audit_complete':False,'training_started':False,'evaluation_started':False,'promotion_allowed':False})
 print('AI100_SUMMARY',json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':
 assert (OUT/'protocol.json').exists() and not (OUT/'completion.json').exists()
 try:main()
 except Exception:
  import traceback
  dump(OUT/'failure.json',{'at':now(),'status':'FAILED','traceback':traceback.format_exc()});raise
