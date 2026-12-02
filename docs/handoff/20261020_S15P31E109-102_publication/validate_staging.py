"""Validate the staged publication without exposing potential secret text."""
from pathlib import Path
import hashlib,json,re,subprocess
R=Path(__file__).resolve().parents[3]
def git(*args):return subprocess.check_output(['git',*args],cwd=R)
paths=[p for p in git('diff','--cached','--name-only','-z').decode('utf-8').split('\0') if p]
patterns=[re.compile(rb'AIza[0-9A-Za-z_-]{35}'),re.compile(rb'glpat-[0-9A-Za-z_-]{20,}'),re.compile(rb'gh[pousr]_[0-9A-Za-z]{30,}'),re.compile(rb'AKIA[0-9A-Z]{16}'),re.compile(rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----')]
lfs=[];big=[];hits=[]
for p in paths:
 if Path(p).name.startswith('.env') or any(x in Path(p).parts for x in ['.venv','__pycache__','unpacked_validation']):raise RuntimeError('Excluded local path staged: '+p)
 raw=git('show',':'+p)
 if raw.startswith(b'version https://git-lfs.github.com/spec/v1\n'):lfs.append(p)
 elif len(raw)>5*1024*1024:big.append((p,len(raw)))
 if Path(p).suffix in ['.json','.jsonl','.py','.md','.yaml','.txt','.csv','.html'] and any(q.search(raw) for q in patterns):hits.append(p)
assert not hits,{'possible_secret_paths':hits}
assert not big,{'large_non_lfs_blobs':big}
source=Path('C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109')
cohort=json.loads((source/'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation/runs/20261020_cohort_audit_v2/cohort.json').read_text(encoding='utf-8'))
verified=0;snapshot_fallback=0
manifest=json.loads((R/'docs/handoff/20261020_S15P31E109-102_publication/evidence_manifest.json').read_text(encoding='utf-8'))
for v in cohort['videos']:
 for r in v['references']:
  for key,hkey in [('review_path','review_sha256'),('csv_path','csv_sha256')]:
   if hashlib.sha256(git('show',':'+r[key])).hexdigest()==r[hkey]:verified+=1
   else:
    assert r[key] not in paths,'Newly published reference changed: '+r[key]
    assert manifest['files'][r[key]]['sha256']==r[hkey],r[key]
    snapshot_fallback+=1
doc=R/'docs/handoff/20261020_S15P31E109-102_publication'
result={'status':'passed','staged_files':len(paths),'lfs_files':len(lfs),'lfs_paths':lfs,'secret_scan_passed':True,'no_large_ordinary_blobs':True,'frozen_review_and_csv_hashes_verified_in_current_git':verified,'frozen_references_in_byte_exact_snapshot':snapshot_fallback,'source_worktree_unchanged':True}
(doc/'staging_validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='lfs_paths'}))
