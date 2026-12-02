"""Run one gated benchmark and local checks; stop before agent frame review."""
import argparse
from datetime import datetime, timezone
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import psutil
from search import HERE, ROOT, dump, sha


def plan(run, cfg):
    assert Path(run).name == run and run not in ['.', '..']
    out = HERE/'runs'/run;before = HERE/'runs'/cfg['frozen_policy_run'];jobs = []

    def py(name, script, *args):
        jobs.append(dict(name=name, args=[sys.executable, '-u', str(HERE/script)]+[str(a) for a in args]))

    py('search', 'border_change_search.py', '--run-id', run)
    py('predictions', 'verify_border_change_predictions.py', run)
    py('selection', 'verify_border_change_selection.py', run)
    py('interval_main_and_conditions', 'verify_interval_matching.py', out, out/'family_conditions')
    py('fixed_tolerances', 'evaluate_border_change_tolerances.py', run)
    py('condition_report', 'report_border_change_conditions.py', run)
    py('export_color_q95', 'export_border_change_condition.py', run, '--family', 'color_border/q95', '--short-name', 'c')
    py('export_background_fixed', 'export_border_change_condition.py', run, '--family', 'background_border/fixed', '--short-name', 'b')
    py('interval_exports', 'verify_interval_matching.py', out/'c', out/'b')
    node = shutil.which('node');assert node, 'Node required for viewer validation'
    for label, suffix in [('main', ''), ('color_q95', 'c'), ('background_fixed', 'b')]:
        folder = out/suffix if suffix else out
        run_name = run+'/'+suffix if suffix else run
        py(label+'_analysis', 'analyze_run.py', folder)
        py(label+'_viewer', 'make_viewer.py', folder)
        jobs.append(dict(name=label+'_viewer_dom', args=[node, str(HERE/'verify_viewer.cjs'), str(folder/'timeline_viewer.html')], dom_folder=str(folder)))
        py(label+'_false_positive_frames', 'extract_unmatched_predictions.py', run_name)
        py(label+'_comparison', 'compare_runs.py', before, folder)
    assert len(jobs) == len({s['name'] for s in jobs}) == 24
    return jobs


def main(run):
    cfgpath = HERE/'config_border_change.json';cfg = json.loads(cfgpath.read_text(encoding='utf-8'))
    out = HERE/'runs'/run;target = HERE/'pipeline_receipts'/(run+'_pipeline.json')
    preflight = HERE/'diagnostics/20261020_border_change_adapter_v1/receipt.json'
    assert not target.exists() and not out.exists(), 'No automatic restart/overwrite'
    proof = json.loads(preflight.read_text(encoding='utf-8'))
    assert proof['status'] == 'passed' and not proof['boundary_search_executed']
    assert all(sha(HERE/n) == h for n, h in proof['source_hashes'].items())
    jobs = plan(run, cfg)
    sources = {Path(a).name: sha(Path(a)) for s in jobs for a in s['args'] if str(a).endswith(('.py', '.cjs'))}
    for n in ['run_border_change_pipeline.py', 'config_border_change.json', 'border_change_model.py',
              'border_change_scores.py', 'event_profile_model.py', 'query_score_archive.py',
              'relative_context.py', 'proposal_context.py', 'search.py', 'verify_calibrated_selection.py',
              'selected_tolerance_diagnostic.py']:
        sources[n] = sha(HERE/n)
    parent = psutil.Process()
    versions = {}
    for name in ['numpy', 'scipy', 'networkx', 'psutil', 'threadpoolctl', 'matplotlib', 'Pillow', 'ruptures', 'opencv-python']:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = 'not installed under this distribution name'
    state = dict(status='starting', created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        process=dict(pid=parent.pid, create_time=parent.create_time(), command=parent.cmdline()),
        source_hashes=sources, preflight_sha256=sha(preflight), python=sys.version, package_versions=versions,
        planned_steps=len(jobs), completed_steps=[], current_step=None, model_calls=0, new_model_forwards=0, paid_calls=0,
        agent_frame_review_complete=False, scope='One local numerical benchmark and24 sequential checks/derived outputs. No Git writes or semantic/original-frame judgment. Failure preserves partial outputs and never restarts.')
    dump(target, state);start = time.perf_counter()
    env = dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2')
    logs = HERE/'pipeline_receipts'/(run+'_output');logs.mkdir(exist_ok=False)
    try:
        for index, job in enumerate(jobs, 1):
            assert all(sha(HERE/n) == h for n, h in sources.items()), 'Source changed;preserve outputs'
            label = f'{index:02d}_'+job['name'];stdout_path = logs/(label+'.stdout.txt');stderr_path = logs/(label+'.stderr.txt')
            then = time.perf_counter()
            with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr:
                proc = subprocess.Popen(job['args'], cwd=HERE, env=env, stdin=subprocess.DEVNULL,
                    stdout=stdout, stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW)
                process = psutil.Process(proc.pid)
                step = dict(name=label, args=job['args'], pid=proc.pid, create_time=process.create_time(), command=process.cmdline())
                state.update(status='running', current_step=step);dump(target, state)
                code = proc.wait()
            step.update(exit_code=code, elapsed_seconds=time.perf_counter()-then,
                        stdout_sha256=sha(stdout_path), stderr_sha256=sha(stderr_path))
            state['completed_steps'].append(step);dump(target, state)
            assert code == 0, ('Step failed;preserve outputs', label, code)
            if 'dom_folder' in job:
                dom = json.loads(stdout_path.read_text(encoding='utf-8'))
                assert dom['status'] == 'passed' and dom['videos'] == 32 and dom['windows'] == 96
                dump(Path(job['dom_folder'])/'viewer_dom_validation.json', dom)
            assert all(sha(HERE/n) == h for n, h in sources.items())
            print(json.dumps(dict(event='border_pipeline_step_complete', step=label)), flush=True)
        assert sha(preflight) == state['preflight_sha256']
        state.update(status='automatic_checks_complete_agent_frame_review_pending', current_step=None,
                     elapsed_seconds=time.perf_counter()-start, completed_utc=datetime.now(timezone.utc).isoformat())
        dump(target, state)
        return 0
    except Exception as error:
        state.update(status='failed_preserve_partial_outputs_no_restart', exception_type=type(error).__name__, message=str(error),
                     elapsed_seconds=time.perf_counter()-start)
        dump(target, state)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('--run-id', required=True)
    parser.add_argument('--show-plan', action='store_true');args = parser.parse_args()
    if args.show_plan:
        cfg = json.loads((HERE/'config_border_change.json').read_text(encoding='utf-8'))
        print(json.dumps(plan(args.run_id, cfg)))
    else:
        raise SystemExit(main(args.run_id))
