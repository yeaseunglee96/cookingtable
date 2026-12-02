"""One original grid/adapter chain; preserve failures and closed per-step logs."""
from datetime import datetime, timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE, ROOT, sha, dump
from multiscale_fusion_sources import source_names


def main():
    target = HERE/'pipeline_receipts/20261021_local_prominence_preparation_v1.json'
    assert not target.exists()
    names = source_names('run_local_prominence_preparation.py', 'probe_local_prominence_grid.py', 'probe_local_prominence_adapter.py',
                         'config_local_prominence_search.json', 'LOCAL_PROMINENCE_SEARCH_PROTOCOL.md', 'LOCAL_SCORE_PROMINENCE_PROTOCOL.md',
                         'LOCAL_SCORE_PROMINENCE_REAL_PROTOCOL.md')
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    me = psutil.Process()
    start = time.perf_counter()
    state = dict(status='starting', pid=me.pid, create_time=me.create_time(), command=me.cmdline(),
                 started_utc=datetime.now(timezone.utc).isoformat(),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 source_hashes={n: sha(HERE/n) for n in names}, completed_steps=[], current_step=None,
                 detector_benchmark=False, paid_calls=0)
    dump(target, state)
    try:
        for number, (name, script) in enumerate([('grid', 'probe_local_prominence_grid.py'), ('adapter', 'probe_local_prominence_adapter.py')], 1):
            assert all(sha(HERE/n) == h for n, h in state['source_hashes'].items())
            out = target.with_name('w61_'+name+'_stdout.txt')
            err = target.with_name('w61_'+name+'_stderr.txt')
            command = [sys.executable, '-X', 'utf8', '-u', script]
            then = time.perf_counter()
            with out.open('xb') as so, err.open('xb') as se:
                child = subprocess.Popen(command, cwd=HERE, env=dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2'),
                    stdin=subprocess.DEVNULL, stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
                p = psutil.Process(child.pid)
                step = dict(number=number, name=name, command=p.cmdline(), pid=p.pid, create_time=p.create_time(),
                            stdout=out.relative_to(HERE).as_posix(), stderr=err.relative_to(HERE).as_posix())
                state.update(status='running', current_step=step)
                dump(target, state)
                code = child.wait()
            step.update(exit_code=code, seconds=time.perf_counter()-then, stdout_sha256=sha(out), stderr_sha256=sha(err))
            state['completed_steps'].append(step)
            dump(target, state)
            assert code == 0, 'Preserve failed preparation; no automatic retry'
            print(json.dumps(dict(event='local_prominence_preparation_step_complete', step=name)), flush=True)
        assert all(sha(HERE/n) == h for n, h in state['source_hashes'].items())
        state.update(status='local_prominence_grid_and_adapter_complete_no_detector_benchmark', current_step=None,
                     completed_utc=datetime.now(timezone.utc).isoformat(), seconds=time.perf_counter()-start)
        dump(target, state)
    except BaseException as error:
        state.update(status='failed_preserve_partial', exception_type=type(error).__name__, message=str(error), seconds=time.perf_counter()-start)
        dump(target, state)
        raise


if __name__ == '__main__':
    main()
