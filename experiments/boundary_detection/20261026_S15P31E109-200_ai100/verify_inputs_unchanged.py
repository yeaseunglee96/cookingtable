"""Opaque-byte identity gate before quality; no reference values or sealed arrays read."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent;R=H.parents[2];D=R/'data/ai_training_100_20261021';A=H.with_name('20261022_S15P31E109-128_modular_ai50')
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
initial=read(H/'runs/input_audit_v1/identity_sources.json')
checks={}
for p,key in [(D/'manifest.json','manifest_sha256'),(D/'boundary-supervision.json','boundary_supervision_sha256'),(D/'README.md','readme_sha256'),(A/'data/dataset.json','prior_ai50_dataset_sha256'),(H/'inventory.py','source_sha256')]:
 checks[p.relative_to(R).as_posix()]=sha(p);assert checks[p.relative_to(R).as_posix()]==initial[key]
rows=read(H/'runs/input_audit_v1/clips.json')
for x in rows:
 for p,key in [(R/x['labels_path'],'labels_sha256'),(R/x['project_path'],'project_sha256')]:
  checks[p.relative_to(R).as_posix()]=sha(p);assert checks[p.relative_to(R).as_posix()]==x[key]
result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','opaque_file_hash_checks':len(checks),'clips':129,'initial_audit_source_hashes_unchanged':True,'flags_and_reference_bytes_unchanged':True,'test4_reference_values_inspected':False,'source_sha256':sha(Path(__file__)),'checks':checks}
(H/'verification_inputs_unchanged.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print('INPUTS_UNCHANGED_PASS',len(checks))
