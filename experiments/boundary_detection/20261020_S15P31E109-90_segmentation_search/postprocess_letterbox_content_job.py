"""Wait on the original raw supervisor, then derive/audit features without models."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE, sha, dump


def main():
    raw_id = '20261020_dino_letterbox_2fps_attempt2'
    raw = HERE / 'feature_sets' / raw_id
    derived_id = '20261020_letterbox_content_profiles_v1'
    launch = json.loads((HERE / 'pipeline_receipts/20261020_dino_letterbox_attempt2_launch.json').read_text(encoding='utf-8'))
    identity = launch['processes']['postprocess']
    target = HERE / 'pipeline_receipts/20261020_letterbox_content_queue_state.json'
    assert not target.exists() and not (HERE / 'feature_sets' / derived_id).exists()
    sources = ['postprocess_letterbox_content_job.py', 'finalize_letterbox_cache.py',
               'letterbox_content_features.py', 'verify_letterbox_content.py',
               'tile_content_features.py', 'activity_profile_features.py',
               'verify_assignment_cycles.py', 'search.py', 'config_letterbox_content.json']
    hashes = {name: sha(HERE / name) for name in sources}
    state = dict(status='checking_original_supervisor', created_utc=datetime.now(timezone.utc).isoformat(),
                 original_supervisor=identity, source_hashes=hashes,
                 raw_protocol_sha256=sha(raw / 'protocol.json'), completed_steps=[],
                 scope='Wait on exact original raw supervisor, finalize raw feature readiness using prior three-frame review, derive/audit unlabeled content. No new encoder, Git writes, detector benchmark or new human review.',
                 new_model_forwards_in_queue=0, paid_calls=0)
    dump(target, state)
    try:
        producer = psutil.Process(identity['pid'])
        assert producer.create_time() == identity['create_time'] and producer.cmdline() == identity['command']
        state.update(status='waiting_on_verified_original_supervisor')
        dump(target, state)
        while True:
            try:
                code = producer.wait(timeout=10)
                assert code == 0, 'Original raw audit failed; preserve it and do not restart'
                state.update(original_supervisor_exit_code=code)
                break
            except psutil.TimeoutExpired:
                assert producer.is_running() and producer.create_time() == identity['create_time']
                state.update(last_verified_alive_utc=datetime.now(timezone.utc).isoformat())
                dump(target, state)
        assert all(sha(HERE / name) == value for name, value in hashes.items())
        assert sha(raw / 'protocol.json') == state['raw_protocol_sha256'] == launch['immutable_protocol_sha256']
        steps = [('raw_readiness', ['finalize_letterbox_cache.py']),
                 ('derive', ['letterbox_content_features.py', '--cache-id', derived_id]),
                 ('independent', ['verify_letterbox_content.py', derived_id])]
        for name, args in steps:
            assert all(sha(HERE / source) == value for source, value in hashes.items())
            stdout = HERE / 'launch_logs' / f'20261020_letterbox_content_queue_{name}.stdout.txt'
            stderr = stdout.with_name(stdout.name.replace('.stdout.', '.stderr.'))
            assert not stdout.exists() and not stderr.exists()
            state.update(status='running_' + name)
            dump(target, state)
            started = time.perf_counter()
            with stdout.open('w', encoding='utf-8') as out, stderr.open('w', encoding='utf-8') as err:
                result = subprocess.run([sys.executable, *args], cwd=HERE, stdout=out, stderr=err)
            state['completed_steps'].append(dict(name=name, command=[sys.executable, *args],
                exit_code=result.returncode, elapsed_seconds=time.perf_counter()-started,
                stdout_sha256=sha(stdout), stderr_sha256=sha(stderr)))
            dump(target, state)
            assert result.returncode == 0, f'{name} failed; preserve all artifacts, no automatic retry'
        derived = HERE / 'feature_sets' / derived_id
        assert json.loads((derived / 'independent_cache_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        assert all(sha(HERE / source) == value for source, value in hashes.items())
        state.update(status='automatic_derived_checks_complete_agent_review_pending',
                     completed_utc=datetime.now(timezone.utc).isoformat(),
                     raw_readiness_sha256=sha(raw / 'publication_validation.json'),
                     derived_validation_sha256=sha(derived / 'independent_cache_validation.json'))
        dump(target, state)
        print(json.dumps(dict(status=state['status'], completed_steps=3)), flush=True)
    except Exception as error:
        state.update(status='failed_preserve_all_queue_outputs', exception_type=type(error).__name__, message=str(error))
        dump(target, state)
        dump(HERE / 'pipeline_receipts/20261020_letterbox_content_queue_failure.json', state)
        raise


if __name__ == '__main__':
    main()
