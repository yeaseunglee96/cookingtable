"""Actual published-source schema guard; never construct model or evaluate cuts."""
import copy
import json
import subprocess
from search import HERE, ROOT, sha, dump
from local_prominence_search_v2 import resolve_archive_run
from multiscale_fusion_sources import source_names


def main():
    target = HERE/'pipeline_receipts/20261021_local_prominence_producer_schema_v2.json'
    assert not target.exists() and not (HERE/'runs/20261021_wave61_local_prominence32_v2').exists()
    names = source_names('probe_local_prominence_producer_schema_v2.py', 'run_local_prominence_search_v2.py',
                         'config_local_prominence_search.json', 'LOCAL_PROMINENCE_RECOVERY_V2.md')
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    cfg = json.loads((HERE/'config_local_prominence_search.json').read_text(encoding='utf-8'))
    source = HERE/'runs'/cfg['source_run']
    pub = json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))
    assert pub['status'] == 'passed' and sha(source/'protocol.json') == pub['artifact_hashes']['protocol.json']
    protocol = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    resolved = resolve_archive_run(cfg, protocol)
    assert resolved == '20261020_wave36_query_calibration32'
    assert 'score_archive_run' not in protocol['config']
    bad = copy.deepcopy(cfg)
    bad['score_archive_run'] = 'wrong_archive'
    try:
        resolve_archive_run(bad, protocol)
    except AssertionError:
        pass
    else:
        raise AssertionError('Wrong archive accepted')
    bad_protocol = copy.deepcopy(protocol)
    del bad_protocol['score_archive']
    try:
        resolve_archive_run(cfg, bad_protocol)
    except KeyError:
        pass
    else:
        raise AssertionError('Missing published identity accepted')
    failed_path = HERE/'pipeline_receipts/20261021_wave61_local_prominence32_search.json'
    failed = json.loads(failed_path.read_text(encoding='utf-8'))
    assert failed['status'] == 'failed_preserve_partial' and failed['steps'][0]['exit_code'] == 1
    assert not (HERE/'runs/20261021_wave61_local_prominence32/protocol.json').exists()
    dump(target, dict(status='passed_actual_source_schema_preflight_only', source_hashes={n: sha(HERE/n) for n in names},
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_publication_sha256=sha(source/'publication_validation.json'), source_protocol_sha256=sha(source/'protocol.json'),
         prior_failed_execution_sha256=sha(failed_path), resolved_score_archive_run=resolved,
         actual_valid_schema_checked=True, wrong_identity_rejected=True, missing_identity_rejected=True,
         model_constructed=False, detector_metrics_computed=False, paid_calls=0))
    print(json.dumps(dict(status='passed_actual_source_schema_preflight_only', archive=resolved, negative_cases=2)), flush=True)


if __name__ == '__main__':
    main()
