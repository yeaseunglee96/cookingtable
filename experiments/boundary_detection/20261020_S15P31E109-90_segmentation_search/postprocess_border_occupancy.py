"""Wait on the exact existing pipeline, then generate fixed mask review sheets."""
import argparse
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
    launch_path = HERE/'pipeline_receipts/20261020_border_occupancy_launch.json'
    launch = json.loads(launch_path.read_text(encoding='utf-8'))
    receipt = HERE/'pipeline_receipts/20261020_border_occupancy_pipeline.json'
    target = HERE/'pipeline_receipts/20261020_border_occupancy_postprocess.json'
    assert not target.exists(), 'No automatic restart'
    sources = {n: sha(HERE/n) for n in ['postprocess_border_occupancy.py', 'review_border_occupancy.py',
                                      'border_occupancy.py', 'border_occupancy_features.py', 'search.py']}
    state = dict(status='verifying_existing_pipeline', created_utc=datetime.now(timezone.utc).isoformat(),
                 execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                 source_hashes=sources, launch_sha256=sha(launch_path), expected_pipeline=launch['supervisor'],
                 model_calls=0, new_model_forwards=0, paid_calls=0, detector_benchmark_complete=False)
    dump(target, state)
    start = time.perf_counter()
    try:
        expected = launch['supervisor']
        pipeline = psutil.Process(expected['pid'])
        assert pipeline.create_time() == expected['create_time'] and pipeline.cmdline() == expected['command']
        assert [Path(a).name for a in expected['command']][-1] == 'run_border_occupancy_pipeline.py'
        while True:
            try:
                code = pipeline.wait(timeout=10)
                state.update(status='pipeline_terminal_checking_artifacts', pipeline_exit_code=code)
                dump(target, state);break
            except psutil.TimeoutExpired:
                assert pipeline.is_running() and pipeline.create_time() == expected['create_time']
                state.update(status='waiting_on_exact_pipeline', last_verified_alive_utc=datetime.now(timezone.utc).isoformat(),
                             wait_seconds=time.perf_counter()-start)
                dump(target, state)
        result = json.loads(receipt.read_text(encoding='utf-8'))
        assert result['status'] == 'passed' and len(result['steps']) == 2
        assert all(s['status'] == 'passed' and s['exit_code'] == 0 for s in result['steps'])
        assert result['source_sha256'] == launch['pipeline_source_sha256']
        assert result['execution_code_commit'] == launch['pipeline_source_commit']
        assert all(sha(HERE/n) == h for n, h in sources.items())
        args = [sys.executable, '-u', str(HERE/'review_border_occupancy.py')]
        out = target.with_name(target.stem+'_stdout.txt');err = target.with_name(target.stem+'_stderr.txt')
        with out.open('xb') as stdout, err.open('xb') as stderr:
            proc = subprocess.Popen(args, cwd=HERE, env=dict(os.environ, PYTHONUTF8='1'),
                stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW)
            process = psutil.Process(proc.pid)
            state.update(status='generating_fixed_review_sheets', review_process=dict(pid=proc.pid, create_time=process.create_time(), command=process.cmdline()))
            dump(target, state);code = proc.wait()
        state.update(review_exit_code=code, stdout_sha256=sha(out), stderr_sha256=sha(err));dump(target, state)
        assert code == 0, 'Preserve failed visual sheet generation;do not restart'
        visual = HERE/'diagnostics/20261020_border_occupancy_visual_v1/receipt.json'
        proof = json.loads(visual.read_text(encoding='utf-8'))
        assert proof['status'] == 'passed_pending_visual_inspection' and len(proof['rows']) == 3
        assert all(sha(ROOT/r['sheet']) == r['sha256'] for r in proof['rows'])
        assert all(sha(HERE/n) == h for n, h in sources.items())
        state.update(status='automatic_checks_complete_agent_visual_review_pending',
                     elapsed_seconds=time.perf_counter()-start, pipeline_receipt_sha256=sha(receipt),
                     visual_receipt_sha256=sha(visual), reviewed_by_agent=False)
        dump(target, state)
    except Exception as error:
        state.update(status='failed_preserve_partial_postprocessing', exception_type=type(error).__name__, message=str(error))
        dump(target, state)
        raise


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
