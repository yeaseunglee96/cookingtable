"""Verifier source/schema/plan preflight,not actual postrun numeric validation."""
import copy
import csv
import json
import subprocess
from search import HERE, ROOT, sha, dump
from local_prominence_grid import configurations, condition
from verify_local_prominence_job import plan, require_terminal_parent
from multiscale_fusion_sources import source_names

RUN = '20261021_wave61_local_prominence32_v2'


def main():
    target = HERE/'pipeline_receipts/20261021_local_prominence_verification_preflight_v1.json'
    assert not target.exists()
    names = source_names('probe_local_prominence_verification_plan.py', 'watch_local_prominence_checks.py',
        'verify_local_prominence_job.py', 'verify_local_prominence_curves.py', 'verify_local_prominence_predictions.py',
        'verify_local_prominence_selection.py', 'verify_interval_matching.py', 'config_local_prominence_search.json',
        'LOCAL_PROMINENCE_VERIFICATION_PROTOCOL.md', 'LOCAL_PROMINENCE_SEARCH_PROTOCOL.md', 'LOCAL_PROMINENCE_RECOVERY_V2.md')
    for n in names:
        if n.endswith('.py'):
            compile((HERE/n).read_text(encoding='utf-8-sig'), n, 'exec')
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    root = HERE/'runs'/RUN
    protocol = json.loads((root/'protocol.json').read_text(encoding='utf-8'))
    cfg = json.loads((HERE/'config_local_prominence_search.json').read_text(encoding='utf-8'))
    assert protocol['config'] == cfg and protocol['run_id'] == RUN
    source = HERE/'runs'/cfg['source_run']
    source_protocol = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    publication = json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))
    assert publication['status'] == 'passed' and publication['artifact_hashes']['protocol.json'] == sha(source/'protocol.json')
    assert cfg['score_archive_run'] == protocol['score_archive']['source_run'] == source_protocol['score_archive']['source_run']
    assert protocol['inputs'] == source_protocol['inputs'] and protocol['fold_by_video'] == source_protocol['fold_by_video']
    configs = configurations(cfg)
    assert len(configs) == 9740 and len({condition(s) for s in configs.values() if s['family'] != 'frozen_wave60'}) == 6
    assert len(protocol['inputs']) == 32 and sum(len(x['boundaries']) for x in protocol['inputs']) == 419
    with (source/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len({(r['objective'], r['video_id']) for r in rows}) == 64
    jobs = plan(RUN)
    assert [name for name, _, _ in jobs] == ['curves', 'predictions', 'selection', 'intervals']
    assert jobs[-1][2] == [str(root), str(root/'family_conditions')]
    valid = dict(status='producer_complete_independent_checks_and_original_review_pending', steps=[dict(exit_code=0)])
    require_terminal_parent(valid)
    rejected = 0
    for bad in [dict(status='running', steps=[dict(exit_code=0)]),
                dict(status=valid['status'], steps=[dict(exit_code=1)]),
                dict(status=valid['status'], steps=[dict(exit_code=0), dict(exit_code=0)])]:
        try:
            require_terminal_parent(bad)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError('Invalid terminal source accepted')
    assert rejected == 3
    try:
        plan('../outside')
    except AssertionError:
        pass
    else:
        raise AssertionError('Unsafe run identifier accepted')
    source_audit = source/'multiscale_fusion_curve_validation.json'
    assert sha(source_audit) == publication['artifact_hashes'][source_audit.name]
    upstream = json.loads(source_audit.read_text(encoding='utf-8'))
    assert 4*upstream['coordinates_recomputed'] == 7923744
    parent_path = HERE/'pipeline_receipts'/(RUN+'_search.json')
    parent = json.loads(parent_path.read_text(encoding='utf-8'))
    assert parent['status'] in ['running', valid['status']]
    dump(target, dict(status='passed_verification_source_and_plan_preflight_only',
        source_hashes={n: sha(HERE/n) for n in names}, source_protocol_sha256=sha(root/'protocol.json'),
        upstream_publication_sha256=sha(source/'publication_validation.json'), observed_original_producer_status=parent['status'],
        configurations=9740, planned_heldout_outputs=311680, planned_selected_rows=448, planned_derived_arrays=36864,
        planned_full_score_coordinates=7923744, planned_rank_rows=77920, planned_choices=56, planned_summaries=14,
        source_selected_control_rows=64, terminal_guard_fixtures=4, nonterminal_or_failed_sources_rejected=3,
        unsafe_run_identifier_rejected=True, plan=jobs, actual_postrun_numeric_checks_executed=False, paid_calls=0,
        scope='Compilation/import closure,actual published schema and frozen plan plus terminal-state refusal fixtures only. Does not validate W61predictions,derived arrays,selection or frames.'))
    print(json.dumps(dict(status='passed_verification_source_and_plan_preflight_only', source_files=len(names), stages=4, terminal_fixtures=4)), flush=True)


if __name__ == '__main__':
    main()
