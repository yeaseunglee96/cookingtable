"""Preserve actual published-curve tolerance-selection execution and failures."""
from datetime import datetime, timezone
import os
import subprocess
import sys
import time
import psutil
from reselect_motion_tolerances import SOURCES
from search import HERE, ROOT, sha, dump


def main():
    names = ['run_motion_tolerance_selection.py']+SOURCES
    for name in names:
        rel = (HERE/name).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+rel], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', rel], cwd=ROOT).strip()
    target = HERE/'pipeline_receipts/20261021_w58_tolerance_selection_v1.json'
    out = HERE/'pipeline_receipts/20261021_w58_tolerance_selection_v1_stdout.txt'
    err = HERE/'pipeline_receipts/20261021_w58_tolerance_selection_v1_stderr.txt'
    assert not target.exists() and not out.exists() and not err.exists()
    assert not (HERE/'diagnostics/20261021_w58_tolerance_selection_v1').exists()
    state = dict(status='starting', started_utc=datetime.now(timezone.utc).isoformat(),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 pid=os.getpid(), create_time=psutil.Process().create_time(), command=psutil.Process().cmdline(),
                 source_hashes={n: sha(HERE/n) for n in names}, paid_calls=0)
    dump(target, state);start = time.perf_counter()
    env = dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    try:
        command = [sys.executable, '-u', 'reselect_motion_tolerances.py']
        with out.open('xb') as so, err.open('xb') as se:
            child = subprocess.Popen(command, cwd=HERE, env=env, stdin=subprocess.DEVNULL,
                                     stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
            state.update(status='running_published_curve_tolerance_selection', child=dict(pid=child.pid,
                         create_time=psutil.Process(child.pid).create_time(), command=command),
                         stdout=out.relative_to(HERE).as_posix(), stderr=err.relative_to(HERE).as_posix())
            dump(target, state);code = child.wait()
        state.update(exit_code=code, stdout_sha256=sha(out), stderr_sha256=sha(err), seconds=time.perf_counter()-start)
        assert code == 0, 'Preserve partial selection;no automatic retry'
        assert all(sha(HERE/n) == h for n, h in state['source_hashes'].items())
        state.update(status='producer_complete_independent_checks_and_scene_review_pending',
                     completed_utc=datetime.now(timezone.utc).isoformat());dump(target, state)
    except Exception as error:
        state.update(status='failed_preserve_partial_selection', exception_type=type(error).__name__, message=str(error))
        dump(target, state);raise


if __name__ == '__main__':main()
