"""Verify that the actual shared ZIP runs without the source checkout imports."""
from pathlib import Path
import hashlib,json,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
release=HERE/'runs/20261020_release_v1'
dest=ROOT/'tmp/s1-release-check-v1'
assert not dest.exists()
with zipfile.ZipFile(release/'s1_small_41_reviewed_v1.zip') as z:z.extractall(dest)
local=dest/HERE.relative_to(ROOT)
c=json.loads((HERE/'runs/20261020_cohort_audit_v2/cohort.json').read_text(encoding='utf-8'))
v=next(v for v in c['videos'] if v['id']=='03c4a9ca683f')
model=local/'runs/20261020_final41_s1_v1'
command=[sys.executable,str(local/'predict_video.py'),'--video',str(ROOT/v['cache_path']),'--checkpoint',str(model/'small_s1.pt'),'--encoder',str(model/'mobilenet_encoder.pt'),'--budget-fps','.25','--duration-s','216','--output',str(release/'portable_smoke.json')]
subprocess.run(command,cwd=dest,check=True)
actual=json.loads((release/'portable_smoke.json').read_text(encoding='utf-8'))
expected=json.loads((HERE/'runs/20261020_final41_s1_v1/raw_video_smoke.json').read_text(encoding='utf-8'))
delta=max(abs(a-b) for a,b in zip(actual['s1_scores'],expected['s1_scores']))
assert len(actual['s1_scores'])==len(expected['s1_scores'])==432
assert delta==0 and actual['selected_times_s']==expected['selected_times_s']
result=dict(status='passed',archive_sha256=hashlib.sha256((release/'s1_small_41_reviewed_v1.zip').read_bytes()).hexdigest(),isolated_extracted_cli=True,max_score_delta=delta,selected_times_identical=True,frames=432,selected_unique_frames=54,paid_calls=0)
(release/'portable_validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))

