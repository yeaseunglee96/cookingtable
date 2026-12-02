"""Wait for the exact W48 supervisor,then audit/export both predeclared pooling families."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE, sha, dump


def main(run):
    folder = HERE/'runs'/run
    target = folder/'extra_postprocess_state.json'
    assert not target.exists(), 'Do not overwrite or restart a recorded extra job'
    launch_path = HERE/'pipeline_receipts/20261020_paired_profiles_launch.json'
    launch = json.loads(launch_path.read_text(encoding='utf-8'))
    assert launch['run_id'] == run
    protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
    assert protocol['config']['paired_reference_methods'] == ['paired1', 'paired3', 'paired7', 'groupmean', 'groupmedian']
    tools = ['verify_paired_endpoint.py', 'verify_profile_selection.py',
             'report_paired_conditions.py', 'compare_runs.py', 'export_activity_family.py',
             'analyze_run.py', 'verify_interval_matching.py', 'make_viewer.py',
             'verify_viewer.cjs', 'extract_unmatched_predictions.py',
             'inspect_profile_recall_tradeoff.py', 'search.py']
    state = dict(status='checking_exact_supervisor', created_utc=datetime.now(timezone.utc).isoformat(),
        launch_receipt_sha256=sha(launch_path), producer_protocol_sha256=sha(folder/'protocol.json'),
        job_source_sha256=sha(Path(__file__)), postprocess_source_hashes={n: sha(HERE/n) for n in tools},
        predeclared_inspections={'paired3': 'c', 'groupmean': 'd'}, completed_steps=[],
        paid_calls=0, new_model_forwards=0,
        scope='Automatic saved-result checks/exports and sampled-frame generation only. Paired3 and groupmean inspected irrespective of scores. No Git writes,detector rerun,agent semantic review or human review.')
    dump(target, state)
    try:
        identity = launch['processes']['postprocess']
        supervisor = psutil.Process(identity['pid'])
        assert supervisor.create_time() == identity['create_time'] and supervisor.cmdline() == identity['command']
        assert supervisor.is_running()
        state.update(status='waiting_on_verified_supervisor', supervisor=identity)
        dump(target, state)
        polls = 0
        while True:
            try:
                code = supervisor.wait(timeout=10)
                state.update(status='supervisor_terminal_checking_artifacts', supervisor_exit_code=code)
                dump(target, state)
                assert code == 0, 'Preserve original supervisor failure;do not restart'
                break
            except psutil.TimeoutExpired:
                assert supervisor.is_running() and supervisor.create_time() == identity['create_time']
                state['last_verified_alive_utc'] = datetime.now(timezone.utc).isoformat()
                dump(target, state); polls += 1
                if polls % 3 == 0:
                    print(json.dumps(dict(event='supervisor_verified_alive', pid=identity['pid'])), flush=True)
        prior = json.loads((folder/'postprocess_state.json').read_text(encoding='utf-8'))
        assert prior['status'] == 'automatic_checks_complete_agent_frame_review_pending'
        assert sha(folder/'protocol.json') == state['producer_protocol_sha256']
        assert all(sha(HERE/n) == h for n, h in state['postprocess_source_hashes'].items())
        for name in ['validation.json', 'profile_membership_validation.json', 'independent_interval_validation.json']:
            assert json.loads((folder/name).read_text(encoding='utf-8'))['status'] == 'passed'
        logs = folder/'extra_postprocess_output'; logs.mkdir(exist_ok=False)
        env = dict(os.environ, PYTHONUTF8='1', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2')

        def step(name, args):
            assert not any(record['name'] == name for record in state['completed_steps'])
            state.update(status='postprocessing', current_step=name); dump(target, state)
            out, err = logs/(name+'.stdout.txt'), logs/(name+'.stderr.txt')
            start = time.perf_counter()
            with out.open('w', encoding='utf-8') as o, err.open('w', encoding='utf-8') as e:
                result = subprocess.run(args, cwd=HERE, env=env, stdout=o, stderr=e)
            state['completed_steps'].append(dict(name=name, args=args, exit_code=result.returncode,
                elapsed_seconds=time.perf_counter()-start, stdout_sha256=sha(out), stderr_sha256=sha(err)))
            dump(target, state)
            assert result.returncode == 0, (name, result.returncode, 'Preserve all outputs')
            print(json.dumps(dict(event='extra_step_complete', name=name)), flush=True)

        py = sys.executable
        step('01_old_endpoint_replay', [py, 'verify_paired_endpoint.py', run])
        step('02_selection_consistency', [py, 'verify_profile_selection.py', run])
        step('03_saved_family_report', [py, 'report_paired_conditions.py', run])
        family = str(folder/'family_conditions')
        for before, after in [('joint75', 'paired1'), ('joint75', 'paired3'), ('joint75', 'paired7'),
                              ('joint75', 'groupmean'), ('joint75', 'groupmedian'), ('paired3', 'groupmean')]:
            step('cmp_'+before+'_'+after, [py, 'compare_runs.py', family, family,
                '--before-variant', before, '--after-variant', after, '--output-name', 'cmp_'+before+'_'+after])
        for rep, short in state['predeclared_inspections'].items():
            out = folder/short
            step(short+'_export', [py, 'export_activity_family.py', run, '--family', rep, '--short-name', short])
            step(short+'_frames', [py, 'analyze_run.py', str(out)])
            step(short+'_intervals', [py, 'verify_interval_matching.py', str(out)])
            step(short+'_viewer', [py, 'make_viewer.py', str(out)])
            step(short+'_dom', ['node', 'verify_viewer.cjs', str(out/'timeline_viewer.html')])
            dom = json.loads((logs/(short+'_dom.stdout.txt')).read_text(encoding='utf-8'))
            assert dom['status'] == 'passed' and dom['videos'] == 32 and dom['windows'] == 96
            dump(out/'viewer_dom_validation.json', dom)
            step(short+'_false_positive_frames', [py, 'extract_unmatched_predictions.py', run+'/'+short])
        step('targeted_paired3_tradeoff', [py, 'inspect_profile_recall_tradeoff.py', run,
            '--reference', 'joint75', '--candidate', 'paired3'])
        assert all(sha(HERE/n) == h for n, h in state['postprocess_source_hashes'].items())
        state.update(status='automatic_extra_complete_agent_review_pending', current_step=None,
            completed_utc=datetime.now(timezone.utc).isoformat())
        dump(target, state)
    except Exception as error:
        state.update(status='failed_preserve_partial_extra_postprocessing', exception_type=type(error).__name__, message=str(error))
        dump(target, state)
        failure = folder/'extra_postprocess_failure.json'; assert not failure.exists(); dump(failure, state)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('run'); main(parser.parse_args().run)
