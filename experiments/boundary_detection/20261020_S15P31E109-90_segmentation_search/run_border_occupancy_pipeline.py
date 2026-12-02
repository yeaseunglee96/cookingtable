"""One producer followed by one audit; preserve process identity and all logs."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE, ROOT, dump, sha


def main():
    cache_id = '20261020_border_occupancy_4fps_v1'
    folder = HERE/'feature_sets'/cache_id
    target = HERE/'pipeline_receipts'/('20261020_border_occupancy_pipeline.json')
    assert not target.exists() and not folder.exists(), 'No automatic rerun or overwrite'
    start = time.perf_counter()
    proof = dict(status='running', created_utc=datetime.now(timezone.utc).isoformat(),
                 source_sha256=sha(Path(__file__)),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 cache_id=cache_id, steps=[], paid_calls=0, new_model_forwards=0,
                 detector_benchmark_complete=False)
    dump(target, proof)
    env = os.environ.copy();env['PYTHONUTF8'] = '1'
    for role, script in [('producer', 'border_occupancy_features.py'),
                         ('audit', 'verify_border_occupancy_features.py')]:
        args = [sys.executable, '-u', str(HERE/script), '--cache-id', cache_id]
        out = target.with_name(target.stem+'_'+role+'_stdout.txt')
        err = target.with_name(target.stem+'_'+role+'_stderr.txt')
        then = time.perf_counter()
        with out.open('xb') as stdout, err.open('xb') as stderr:
            proc = subprocess.Popen(args, cwd=HERE, env=env, stdin=subprocess.DEVNULL,
                                    stdout=stdout, stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW)
            process = psutil.Process(proc.pid)
            step = dict(role=role, script=script, source_sha256=sha(HERE/script),
                        pid=proc.pid, create_time=process.create_time(), command=process.cmdline(), status='running')
            proof['steps'].append(step);dump(target, proof)
            code = proc.wait()
        step.update(status='passed' if code == 0 else 'failed', exit_code=code,
                    elapsed_seconds=time.perf_counter()-then, stdout_sha256=sha(out), stderr_sha256=sha(err))
        dump(target, proof)
        if code:
            proof.update(status='failed_preserve_partial_outputs_no_restart', elapsed_seconds=time.perf_counter()-start)
            dump(target, proof)
            return code
    producer = json.loads((folder/'validation.json').read_text(encoding='utf-8'))
    audit = json.loads((folder/'independent_validation.json').read_text(encoding='utf-8'))
    assert producer['status'] == audit['status'] == 'passed'
    assert sha(Path(__file__)) == proof['source_sha256']
    proof.update(status='passed', elapsed_seconds=time.perf_counter()-start,
                 producer_validation_sha256=sha(folder/'validation.json'),
                 independent_validation_sha256=sha(folder/'independent_validation.json'),
                 producer_decoded_frames=producer['new_decoded_frames'],
                 audit_decoded_frames=audit['new_decoded_frames'],
                 independent_geometry_frames=audit['independent_geometry_frames'])
    dump(target, proof)
    print(json.dumps(proof), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
