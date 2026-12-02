"""다시 판독하지 않고 고정 S3 결과를 검증한다."""
import os,json,hashlib
from pathlib import Path
from core import save
root=Path(os.environ['S4_ROOT']);source=Path(os.environ['S3_REUSE_ROOT']);code=Path(__file__).parent
assert json.loads((root/'out/s3_failures.json').read_text())==[]
rows=json.loads((root/'out/s3_rows.json').read_text());refs=json.loads((code/'train_targets.json').read_text())['clips'];assert set(rows)==set(refs)
for clip,ref in refs.items():
 assert sorted(r['t'] for r in rows[clip])==list(range(0,ref['n'],3))
for name in ['s3_windows.json','train_targets.json','prompt_read.txt']:
 assert (code/name).read_bytes()==(source/'code'/name).read_bytes()
save(root/'out/reused_s3.json',{'source':str(source),'rows_sha256':hashlib.sha256((root/'out/s3_rows.json').read_bytes()).hexdigest(),'clips':len(rows),'frames':sum(len(v) for v in rows.values()),'fresh_s3_calls':0,'human_reviewed':False})
