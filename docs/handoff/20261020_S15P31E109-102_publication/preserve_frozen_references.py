"""Preserve frozen label bytes separately from newer/live repository labels."""
from pathlib import Path
import json,hashlib,zipfile
R=Path(__file__).resolve().parents[3];S=Path('C:/Users/SSAFY/Desktop/robotable_hj_workspace/S15P31E109')
D=Path(__file__).resolve().parent
manifest=json.loads((D/'evidence_manifest.json').read_text(encoding='utf-8'))
cohort=json.loads((S/'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation/runs/20261020_cohort_audit_v2/cohort.json').read_text(encoding='utf-8'))
archive=R/manifest['archive'];known={m['sha256'] for m in manifest['files'].values()};added=[]
with zipfile.ZipFile(archive,'a',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for v in cohort['videos']:
  for ref in v['references']:
   for key,hkey in [('review_path','review_sha256'),('csv_path','csv_sha256')]:
    name=ref[key];raw=(S/name).read_bytes();digest=hashlib.sha256(raw).hexdigest();assert digest==ref[hkey],name
    if name in manifest['files']:continue
    if digest not in known:z.writestr('objects/'+digest,raw);known.add(digest)
    manifest['files'][name]={'sha256':digest,'bytes':len(raw),'external_frozen_reference':True};added.append(name)
 z.writestr('MANIFEST_v2.json',json.dumps({'schema':2,'files':manifest['files'],'excluded':manifest['excluded']},ensure_ascii=False,indent=2))
manifest['archive_sha256']=hashlib.sha256(archive.read_bytes()).hexdigest();manifest['schema']=2;manifest['current_internal_manifest']='MANIFEST_v2.json'
(D/'evidence_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
receipt={'status':'passed','new_frozen_reference_paths':len(added),'archive_bytes':archive.stat().st_size,'archive_sha256':manifest['archive_sha256'],'archive_paths':len(manifest['files']),'live_reference_paths_overwritten':False}
(D/'frozen_reference_snapshot.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt))
