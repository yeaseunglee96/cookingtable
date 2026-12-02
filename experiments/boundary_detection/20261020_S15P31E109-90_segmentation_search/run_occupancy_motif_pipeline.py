"""One W52 numerical pipeline; semantic review and publication remain separate."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE, ROOT, sha, dump


def plan(run):
    assert Path(run).name == run and run not in ['.', '..']
    out = HERE/'runs'/run
    return [('search', 'occupancy_motif_search.py', ['--run-id', run]),
            ('predictions', 'verify_occupancy_motif_predictions.py', [run]),
            ('selection', 'verify_occupancy_motif_selection.py', [run]),
            ('intervals', 'verify_interval_matching.py', [str(out), str(out/'family_conditions')])]


def main(run):
    jobs = plan(run);out = HERE/'runs'/run
    target = HERE/'pipeline_receipts'/(run+'_pipeline.json')
    logs = HERE/'pipeline_receipts'/(run+'_output')
    assert not target.exists() and not logs.exists() and not out.exists(), 'No automatic restart or overwrite'
    cfgpath = HERE/'config_occupancy_motif.json';cfg = json.loads(cfgpath.read_text(encoding='utf-8'))
    preflight = HERE/'diagnostics'/cfg['occupancy_score_preflight']/'receipt.json'
    checked = json.loads(preflight.read_text(encoding='utf-8'))
    assert checked['status'] == 'passed' and not checked['completed_detector_benchmark']
    assert all(sha(HERE/n) == h for n, h in checked['source_hashes'].items())
    assert all(sha(preflight.parent/n) == h for n, h in checked['outputs'].items())
    names = ['run_occupancy_motif_pipeline.py', 'occupancy_motif_search.py', 'occupancy_motif_model.py',
             'occupancy_motif_scores.py', 'occupancy_motifs.py', 'config_occupancy_motif.json',
             'OCCUPANCY_MOTIF_SEARCH_PROTOCOL.md', 'verify_occupancy_motif_predictions.py',
             'verify_occupancy_motif_selection.py', 'verify_interval_matching.py',
             'verify_calibrated_selection.py', 'query_score_archive.py', 'border_change_model.py',
             'event_profile_model.py', 'relative_context.py', 'proposal_context.py', 'search.py']
    sources = {n:sha(HERE/n) for n in names}
    for name in names:
        relative = (HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip(), 'Commit source before execution'
    process = psutil.Process()
    state = dict(status='starting', run_id=run, started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        controller_pid=os.getpid(), controller_create_time=process.create_time(), controller_command=process.cmdline(),
        source_hashes=sources, preflight_sha256=sha(preflight), completed_steps=[], current_step=None,
        paid_calls=0, new_model_forwards=0,
        scope='Four numerical steps only. Fixed-tolerance diagnostics, density/frequency analysis, original-frame review and publication remain required.')
    dump(target, state);logs.mkdir();start = time.perf_counter()
    env = dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2')
    try:
        for index, (name, script, args) in enumerate(jobs, 1):
            assert all(sha(HERE/n) == h for n, h in sources.items())
            label = f'{index:02d}_{name}';stdout = logs/(label+'.stdout.txt');stderr = logs/(label+'.stderr.txt')
            command = [sys.executable, '-u', str(HERE/script)]+args;t = time.perf_counter()
            with stdout.open('xb') as sout, stderr.open('xb') as serr:
                child = subprocess.Popen(command, cwd=HERE, env=env, stdin=subprocess.DEVNULL,
                    stdout=sout, stderr=serr, creationflags=subprocess.CREATE_NO_WINDOW)
                live = psutil.Process(child.pid)
                step = dict(name=label, args=command, pid=child.pid, create_time=live.create_time(), command=live.cmdline())
                state.update(status='running', current_step=step);dump(target, state)
                code = child.wait()
            step.update(exit_code=code, seconds=time.perf_counter()-t, stdout_sha256=sha(stdout), stderr_sha256=sha(stderr))
            state['completed_steps'].append(step);dump(target, state)
            assert code == 0, (label, code, 'Preserve partial outputs;do not restart automatically')
            assert all(sha(HERE/n) == h for n, h in sources.items())
            print(json.dumps(dict(event='motif_numerical_step_complete', step=label)), flush=True)
        assert sha(preflight) == state['preflight_sha256']
        state.update(status='numerical_checks_complete_analysis_and_original_frame_review_pending', current_step=None,
                     seconds=time.perf_counter()-start, completed_utc=datetime.now(timezone.utc).isoformat())
        dump(target, state)
    except Exception as error:
        state.update(status='failed_preserve_partial_outputs_no_restart', exception_type=type(error).__name__, message=str(error), seconds=time.perf_counter()-start)
        dump(target, state);raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--run-id', required=True);parser.add_argument('--show-plan', action='store_true')
    args = parser.parse_args()
    if args.show_plan:print(json.dumps(plan(args.run_id)))
    else:main(args.run_id)
