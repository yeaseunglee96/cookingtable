"""One W61 producer,requiring closed successful grid/adapter preparation first."""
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
    run = '20261021_wave61_local_prominence32_v2'
    target = HERE/'pipeline_receipts'/(run+'_search.json')
    assert not target.exists() and not (HERE/'runs'/run).exists()
    failure_path=HERE/'pipeline_receipts/20261021_wave61_local_prominence32_search.json'
    failed=json.loads(failure_path.read_text(encoding='utf-8'));assert failed['status']=='failed_preserve_partial' and len(failed['steps'])==1 and failed['steps'][0]['exit_code']==1
    assert not (HERE/'runs/20261021_wave61_local_prominence32/protocol.json').exists()
    checked_path=HERE/'pipeline_receipts/20261021_local_prominence_producer_schema_v2.json'
    checked=json.loads(checked_path.read_text(encoding='utf-8'));assert checked['status']=='passed_actual_source_schema_preflight_only'
    assert all(sha(HERE/n)==h for n,h in checked['source_hashes'].items())
    prep = HERE/'pipeline_receipts/20261021_local_prominence_preparation_v1.json'
    prior = json.loads(prep.read_text(encoding='utf-8'))
    assert prior['status'] == 'local_prominence_grid_and_adapter_complete_no_detector_benchmark'
    assert len(prior['completed_steps']) == 2 and all(s['exit_code'] == 0 for s in prior['completed_steps'])
    for step in prior['completed_steps']:
        for field in ['stdout', 'stderr']:
            assert sha(HERE/step[field]) == step[field+'_sha256']
    assert all(sha(HERE/n) == h for n, h in prior['source_hashes'].items())
    names = source_names('run_local_prominence_search_v2.py', 'local_prominence_search_v2.py', 'probe_local_prominence_adapter.py',
                         'probe_local_prominence_grid.py', 'run_local_prominence_preparation.py',
                         'config_local_prominence_search.json', 'LOCAL_PROMINENCE_SEARCH_PROTOCOL.md',
                         'LOCAL_SCORE_PROMINENCE_PROTOCOL.md', 'LOCAL_SCORE_PROMINENCE_REAL_PROTOCOL.md','LOCAL_PROMINENCE_RECOVERY_V2.md','probe_local_prominence_producer_schema_v2.py')
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    me = psutil.Process()
    start = time.perf_counter()
    state = dict(status='starting', wrapper_pid=me.pid, wrapper_create_time=me.create_time(), wrapper_command=me.cmdline(),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 source_hashes={n: sha(HERE/n) for n in names}, started_utc=datetime.now(timezone.utc).isoformat(),
                 preparation_receipt_sha256=sha(prep), prior_failed_execution_sha256=sha(failure_path), actual_schema_preflight_sha256=sha(checked_path), steps=[], current_step=None, paid_calls=0)
    dump(target, state)
    try:
        command = [sys.executable, '-X', 'utf8', '-u', 'local_prominence_search_v2.py', '--run-id', run]
        out = target.with_name('w61_v2_producer_stdout.txt')
        err = target.with_name('w61_v2_producer_stderr.txt')
        with out.open('xb') as so, err.open('xb') as se:
            child = subprocess.Popen(command, cwd=HERE, env=dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2'),
                stdin=subprocess.DEVNULL, stdout=so, stderr=se, creationflags=subprocess.CREATE_NO_WINDOW)
            p = psutil.Process(child.pid)
            state.update(status='running', current_step='producer', pid=p.pid, process_create_time=p.create_time(), command=p.cmdline())
            dump(target, state)
            code = child.wait()
        state['steps'].append(dict(name='producer', command=command, exit_code=code, seconds=time.perf_counter()-start,
            stdout=out.relative_to(HERE).as_posix(), stderr=err.relative_to(HERE).as_posix(), stdout_sha256=sha(out), stderr_sha256=sha(err)))
        dump(target, state)
        assert code == 0, 'Preserve failure; no automatic restart'
        assert all(sha(HERE/n) == h for n, h in state['source_hashes'].items())
        state.update(status='producer_complete_independent_checks_and_original_review_pending', current_step=None,
                     completed_utc=datetime.now(timezone.utc).isoformat(), seconds=time.perf_counter()-start)
        dump(target, state)
    except BaseException as error:
        state.update(status='failed_preserve_partial', exception_type=type(error).__name__, message=str(error), seconds=time.perf_counter()-start)
        dump(target, state)
        raise


if __name__ == '__main__':
    main()
