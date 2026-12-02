"""Run complete verification after extraction; publish the consumer marker last."""
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from prepare_data import atomic_json, sha

status_path=HERE/'features/status.json'
while True:
    if status_path.exists() and json.loads(status_path.read_text(encoding='utf-8')).get('status')=='READY':
        break
    time.sleep(5)

test_code='''import sys,unittest
suite=unittest.defaultTestLoader.discover(sys.argv[1],pattern="test_data.py")
result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() and result.testsRun==7 and not result.skipped else 1)
'''
begin=time.perf_counter()
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
result=subprocess.run([sys.executable,'-c',test_code,str(HERE/'tests')],
                      cwd=HERE,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
log=HERE/'data/tests_final.log'
log.write_bytes(result.stdout)
if result.returncode:
    atomic_json(HERE/'data/final_validation.json',dict(status='FAILED',returncode=result.returncode,
                tests_log_sha256=sha(log),elapsed_s=time.perf_counter()-begin))
    raise SystemExit('Full data verification failed; no READY marker emitted')

dataset=json.loads((HERE/'data/dataset.json').read_text(encoding='utf-8'))
manifest=json.loads((HERE/'features/manifest.json').read_text(encoding='utf-8'))
prepared=json.loads((HERE/'data/preparation_receipt.json').read_text(encoding='utf-8'))
assert len(dataset['videos'])==manifest['clips']==65
assert dataset['preparation_status']==manifest['status']=='READY'
assert len({v['original_sha256'] for v in dataset['videos']})==50
assert all(s['reviewed'] is False for v in dataset['videos'] for s in v['segments'])
validation=dict(status='PASS',tests=7,skipped=0,tests_log_sha256=sha(log),
                elapsed_s=time.perf_counter()-begin,
                code_sha256={name:sha(HERE/name) for name in ['prepare_data.py','extract_features.py','tests/test_data.py']})
atomic_json(HERE/'data/final_validation.json',validation)
snapshot=HERE/'data/source_snapshot'
snapshot.mkdir(exist_ok=True)
for name in ['prepare_data.py','extract_features.py','tests/test_data.py']:
    (snapshot/Path(name).name).write_bytes((HERE/name).read_bytes())
marker=dict(schema='modular-ai50-ready-v1',status='READY',
            ready_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            dataset_commit=dataset['dataset_commit'],reference_status='unreviewed_ai_only',
            dataset_path='data/dataset.json',dataset_sha256=sha(HERE/'data/dataset.json'),
            feature_manifest_path='features/manifest.json',feature_manifest_sha256=sha(HERE/'features/manifest.json'),
            extractor_config_sha256=sha(HERE/'features/extractor.json'),
            final_validation_sha256=sha(HERE/'data/final_validation.json'),
            originals=50,clips=65,groups=6,samples=manifest['samples'])
atomic_json(HERE/'data/READY.json',marker)

replay=json.loads((HERE/'data/cpu_embedding_replay.json').read_text(encoding='utf-8'))
report=HERE/'reports/worker1.md'
text=f'''
## READY — complete data and features

All65 clips /50 original identities /6 groups are complete, with {manifest['samples']} actual decoded observations. Data is READY for Worker2; atomic marker: data/READY.json (schema modular-ai50-ready-v1).

- dataset.json SHA256: `{marker['dataset_sha256']}`
- features/manifest.json SHA256: `{marker['feature_manifest_sha256']}`
- features/extractor.json SHA256: `{marker['extractor_config_sha256']}`
- Ready time UTC: {marker['ready_at_utc']}
- Duration: {prepared['duration_s']:.9f}s; verified media bytes: {prepared['media_bytes']}.
- Measured extraction decode: {manifest['decode_s']:.6f}s; embedding: {manifest['embedding_s']:.6f}s; extraction wall (including overlapped transfer wait): {manifest['elapsed_s']:.6f}s. Preparation including selective transfer: {prepared['elapsed_s']:.6f}s. These overlap; do not sum as elapsed wall time.
- Final verification:7 tests PASS,0 skipped; data/tests_final.log and data/final_validation.json. Full NPZ schema/dtypes, media+feature hashes, fingerprint mismatch rejection, source isolation, immutable labels/masks, actual PTS and locality verified. Final test wall: {validation['elapsed_s']:.6f}s.
- CPU encoder replay first4 samples max absolute error: {replay['max_absolute_error']:.12g} (tolerance1e-4). This is encoder verification, separate from Worker2's TCN replay1e-5 contract.

Commands: CUDA Python prepare_data.py --fetch; CUDA Python extract_features.py --stream; CUDA Python data/finish_data.py (runs unittest discovery, publishes marker only after full pass). Code snapshots and environment versions are in data/source_snapshot/ and data/environment.json. Per-clip extraction commands, times, PTS endpoints and SHA/fingerprint receipts are in features/<clipSHA>.json. Raw NPZ features contain no labels. data/frozen/ preserves original source JSON/CSV/provider receipts and pointers. All source human-review flags remain false.

Limitations: unreviewed AI-reference experiment, not human accuracy; test is4 originals from4 external recorded groups; TRAIN has one broad group and strict group OOF is unavailable; first/current spatial differences downsample224->96 and have no small-event recovery guarantee; support intervals are endpoint hulls of discrete observations. Original full-source identities are preserved, while bytes verified are the65 retained clips; untrimmed originals were not downloaded. No new encoder/provider call, push/merge or AWS change. Local uncommitted/unshared artifacts only.

Worker1 data/features scope complete. Worker2 owns training/evaluation; coordinator owns integration and Jira completion. No protocol/ownership expansion question remains.
'''
report.write_text(report.read_text(encoding='utf-8')+text,encoding='utf-8')
print(json.dumps(marker,indent=2),flush=True)
