"""Execute committed derivation and separate replay after full source publication."""
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from motion_appearance_sources import MotionAppearanceSources
from search import HERE, ROOT, sha, dump

SOURCES = ['run_motion_appearance_preparation.py', 'derive_motion_appearance.py', 'verify_motion_appearance.py',
           'publish_motion_appearance.py', 'motion_appearance_sources.py', 'motion_appearance_geometry.py',
           'motion_appearance_timing.py', 'probe_motion_appearance_geometry.py', 'MOTION_GATED_APPEARANCE_PROTOCOL.md', 'search.py']


def main():
    for name in SOURCES:
        rel = (HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+rel], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', rel], cwd=ROOT).strip()
    inputs = MotionAppearanceSources()
    target = HERE/'pipeline_receipts/20261021_motion_appearance_preparation_v1.json'
    logs = HERE/'pipeline_receipts/motion_appearance_v1_logs';assert not target.exists() and not logs.exists()
    assert not (HERE/'feature_sets/20261021_motion_gated_appearance_v1').exists()
    state = dict(status='starting', started_utc=datetime.now(timezone.utc).isoformat(), pid=os.getpid(),
                 create_time=psutil.Process().create_time(), command=psutil.Process().cmdline(),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 source_hashes={n: sha(HERE/n) for n in SOURCES}, source_receipt=inputs.receipt,
                 completed_steps=[], detector_benchmark_run=False, paid_calls=0)
    logs.mkdir();dump(target, state);start = time.perf_counter()
    env = dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    try:
        for name, script in [('derive', 'derive_motion_appearance.py'), ('replay', 'verify_motion_appearance.py')]:
            assert all(sha(HERE/n) == h for n, h in state['source_hashes'].items())
            out, err = logs/(name+'.out.txt'), logs/(name+'.err.txt');command = [sys.executable, '-u', script]
            with out.open('xb') as so, err.open('xb') as se:
                child = subprocess.Popen(command, cwd=HERE, env=env, stdin=subprocess.DEVNULL, stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
                step = dict(name=name, command=command, pid=child.pid, create_time=psutil.Process(child.pid).create_time(),
                            stdout=out.relative_to(HERE).as_posix(), stderr=err.relative_to(HERE).as_posix())
                state.update(status='running_'+name, current_step=step);dump(target, state);code = child.wait()
            step.update(exit_code=code, stdout_sha256=sha(out), stderr_sha256=sha(err));state['completed_steps'].append(step);dump(target, state)
            assert code == 0, (name, code, 'Preserve partial outputs;no automatic restart')
        assert inputs.unchanged() and all(sha(HERE/n) == h for n, h in state['source_hashes'].items())
        state.update(status='passed_derivation_and_replay_only', current_step=None, seconds=time.perf_counter()-start,
                     completed_utc=datetime.now(timezone.utc).isoformat());dump(target, state)
    except Exception as error:
        state.update(status='failed_preserve_partial_preparation', exception_type=type(error).__name__, message=str(error))
        dump(target, state);raise


if __name__ == '__main__':main()
