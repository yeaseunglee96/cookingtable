"""Bind W47 saved-output audits and completed sampled-frame evidence."""
from datetime import datetime, timezone
import json
from pathlib import Path
from search import HERE, ROOT, sha, dump


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder = HERE/'runs/20261020_wave47_anchored_profiles32'
    target = folder/'publication_validation.json'
    assert not target.exists(), 'Preserve the first publication receipt'
    protocol = read(folder/'protocol.json')
    validation = read(folder/'validation.json')
    assert validation['status'] == 'passed' and validation['conditions'] == 129152
    assert all(validation[k] for k in validation if k.endswith('_unchanged'))
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    assert sha(HERE/'anchored_profile_search.py') == protocol['execution_source_sha256']
    assert sha(HERE/protocol['config_file']) == protocol['config_sha256']
    items = protocol['inputs']
    assert len(items) == 32 and len({r['source_group'] for r in items}) == 22
    assert sum(len(r['boundaries']) for r in items) == 419
    assert sum(len(r['segments']) for r in items) == 451
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items)
    assert all(protocol['config'][k] is False for k in
               ['paid_api_calls_allowed', 'new_encoder_training', 'new_trainable_head'])
    states = [('postprocess_state.json', 'postprocess_output', 7,
               'automatic_checks_complete_agent_frame_review_pending', 'producer_exit_code'),
              ('extra_postprocess_state.json', 'extra_postprocess_output', 21,
               'automatic_extra_complete_agent_review_pending', 'supervisor_exit_code')]
    for name, logs, expected, status, exit_key in states:
        state = read(folder/name)
        assert state['status'] == status and state[exit_key] == 0
        assert len(state['completed_steps']) == expected
        assert all(sha(HERE/n) == h for n, h in state['postprocess_source_hashes'].items())
        for step in state['completed_steps']:
            assert step['exit_code'] == 0
            assert sha(folder/logs/(step['name']+'.stdout.txt')) == step['stdout_sha256']
            assert sha(folder/logs/(step['name']+'.stderr.txt')) == step['stderr_sha256']
    checks = ['validation.json', 'independent_validation.json', 'independent_interval_validation.json',
              'profile_membership_validation.json', 'inherited_control_validation.json',
              'endpoint_replay_validation.json', 'selection_consistency_validation.json',
              'family_conditions/independent_interval_validation.json',
              'family_conditions/report_consistency_validation.json', 'viewer_dom_validation.json',
              'fixed_tolerance_validation.json']
    for short in ['c', 'd']:
        checks += [short+'/'+n for n in ['validation.json', 'independent_validation.json',
                   'independent_interval_validation.json', 'viewer_dom_validation.json']]
    assert all(read(folder/n)['status'] == 'passed' for n in checks)
    membership = read(folder/'profile_membership_validation.json')
    assert (membership['predictions_checked'], membership['total_selected_boundary_rows_checked'],
            membership['selected_utility_optima_checked']) == (129152, 448, 384)
    assert membership['maximum_utility_gap'] <= 1e-12
    curves = membership['curve_validation']
    assert (curves['curves_checked'], curves['old4fps_curves_exact'],
            curves['candidate_positions_checked'], curves['native_distance_samples_checked'],
            curves['diagonal2fps_points_checked']) == (3072, 1536, 660312, 2304, 284224)
    assert curves['maximum_interpolation_error'] <= 1e-12
    assert curves['maximum_diagonal_vs_archived_error'] <= 5e-8
    assert curves['maximum_sample_ratio_error'] <= 5e-8
    endpoint = read(folder/'endpoint_replay_validation.json')
    assert (endpoint['prediction_arrays_exact'], endpoint['validation_metric_rows_exact'],
            endpoint['training_aggregate_rows_exact'], endpoint['selected_choices_exact']) == (64512, 64512, 16128, 24)
    assert endpoint['source_run'] == '20261020_wave42_joint_profiles32'
    endpoint_note = read(folder/'endpoint_scope_note.json')
    assert endpoint_note['status'] == 'passed'
    assert endpoint_note['original_receipt_sha256'] == sha(folder/'endpoint_replay_validation.json')
    assert endpoint_note['authoritative_source_run'] == endpoint['source_run']
    checks += ['endpoint_scope_note.json', 'fixed_tolerance_scope.md']
    selection = read(folder/'selection_consistency_validation.json')
    assert (selection['training_ranking_rows_checked'], selection['selected_choices_checked'],
            selection['selected_summary_rows_checked']) == (32288, 56, 14)
    tolerances = read(folder/'fixed_tolerance_validation.json')
    assert (tolerances['per_video_rows_checked'], tolerances['original1s_rows_exact'],
            tolerances['summary_rows'], tolerances['selection_repeated']) == (896, 448, 28, False)
    assert all(sha(folder/n) == h for n, h in tolerances['output_hashes'].items())
    for short, count in [('', 64), ('c', 64), ('d', 64), ('family_conditions', 384)]:
        assert read(folder/short/'independent_interval_validation.json')['rows_checked'] == count
    for short in ['', 'c', 'd']:
        dom = read(folder/short/'viewer_dom_validation.json')
        assert dom['videos'] == 32 and dom['windows'] == 96
    reviews = [('', 'visual_cases.json', 'visual_review.md'),
               ('false_positive_review', 'cases.json', 'review.md'),
               ('c', 'visual_cases.json', 'visual_review.md'),
               ('c/false_positive_review', 'cases.json', 'review.md'),
               ('d', 'visual_cases.json', 'visual_review.md'),
               ('d/false_positive_review', 'cases.json', 'review.md'),
               ('recall_tradeoff_cases', 'cases.json', 'review.md')]
    totals = dict(standard_direct=0, standard_reused=0, targeted_direct=0, targeted_reused=0)
    for sub, metadata, review in reviews:
        base = folder/sub
        receipt = read(base/'agent_review_complete.json')
        cases = read(base/metadata)
        assert receipt['status'] == 'agent_sampled_frame_review_complete'
        assert receipt['human_review'] is False and receipt['full_video_playback'] is False
        assert receipt['case_metadata_sha256'] == sha(base/metadata)
        assert receipt['review_sha256'] == sha(base/review)
        assert receipt['cases'] == len(cases)
        assert len(cases) == (3 if sub == 'recall_tradeoff_cases' else 4)
        hashes = {c['image']: sha(base/c['image']) for c in cases}
        assert hashes == receipt['image_hashes']
        assert all(c['image_sha256'] == hashes[c['image']] for c in cases)
        evidence = receipt['evidence']
        assert {e['image'] for e in evidence} == set(hashes) and len(evidence) == len(cases)
        reused = 0
        for e in evidence:
            assert hashes[e['image']] == e['image_sha256']
            if e['mode'] == 'verified_identical_prior_visual_review_reused':
                reused += 1
                prior_path = HERE/e['prior_receipt']
                prior = read(prior_path)
                assert sha(prior_path) == e['prior_receipt_sha256']
                assert prior['status'] == 'agent_sampled_frame_review_complete'
                assert sha(HERE/e['prior_review']) == e['prior_review_sha256'] == prior['review_sha256']
                image = HERE/e['prior_image']
                assert sha(image) == e['image_sha256'] == prior['image_hashes'][image.relative_to(prior_path.parent).as_posix()]
            else:
                assert e['mode'] == 'directly_inspected_this_review'
        assert receipt['verified_identical_reused'] == reused
        assert receipt['newly_inspected'] == len(cases)-reused
        prefix = 'targeted' if sub == 'recall_tradeoff_cases' else 'standard'
        totals[prefix+'_direct'] += len(cases)-reused
        totals[prefix+'_reused'] += reused
        checks += [(sub+'/' if sub else '')+n for n in ['agent_review_complete.json', metadata, review]]
    assert totals['standard_direct']+totals['standard_reused'] == 24
    assert totals['targeted_direct']+totals['targeted_reused'] == 3
    checks += ['postprocess_state.json', 'extra_postprocess_state.json',
               'family_conditions/inspection_exports.json', 'recall_tradeoff_cases/receipt.json', 'interpretation.md']
    raw = ['protocol.json', 'configurations.json', 'predictions.jsonl.gz', 'directed_score_curves.jsonl.gz',
           'per_video_scores.csv', 'crossfit_summary.json',
           'crossfit_per_video_scores.csv', 'selected_by_fold.json', 'family_conditions/summary.json',
           'family_conditions/crossfit_per_video_scores.csv', 'family_conditions/predictions.jsonl.gz']
    raw += [f'outer_fold_{fold}_selection_scores.csv' for fold in range(4)]
    comparisons = ['cmp_joint75_diag2', 'cmp_joint75_warp1', 'cmp_joint75_warp2',
                   'cmp_diag2_warp1', 'cmp_diag2_warp2']
    additional = ['pipeline_receipts/20261020_anchored_profiles_launch.json',
                  'diagnostics/20261020_anchored_integration_v1/validation.json',
                  'pipeline_receipts/20261020_anchored_extra_launch.json',
                  'pipeline_receipts/20261020_anchored_terminal_validation.json',
                  'pipeline_receipts/20261020_wave47_summary_visual_review.json',
                  'pipeline_receipts/20261020_wave47_fixed_tolerances_pipeline.json']
    assert read(HERE/additional[0])['unit_tests_passed'] == 164
    assert read(HERE/additional[-1])['status'] == 'passed'
    result = dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(),
        verifier_sha256=sha(Path(__file__)), raw_prediction_records=129152,
        main_selected_boundary_rows=64, conditional_selected_boundary_rows=384,
        independent_utility_optima=384, maximum_utility_gap=membership['maximum_utility_gap'],
        curves_checked=3072, old4fps_curves_exact=1536, independent_interpolation_positions=660312,
        native_distance_samples_checked=2304, diagonal2fps_points_checked=284224,
        endpoint_arrays_and_metrics_exact=64512, endpoint_training_aggregates_exact=16128, endpoint_choices_exact=24,
        training_ranking_rows_audited=32288, selected_choices_audited=56, selected_summary_rows_audited=14,
        fixed_tolerance_rows=896, original_1s_selected_rows_exact=448, unit_tests_passed_before_run=164,
        sampled_frame_review=totals, validations={n: sha(folder/n) for n in checks},
        raw_output_hashes={n: sha(folder/n) for n in raw},
        comparison_hashes={n: sha(folder/'family_conditions'/n/'paired_uncertainty.json') for n in comparisons},
        additional_receipts={n: sha(HERE/n) for n in additional}, qa_plan_sha256=sha(HERE/'ANCHORED_REVIEW_PLAN.md'),
        producer_exit_code=0, paid_calls=0, new_model_forwards_in_benchmark=0, supervised_head_training=False,
        scope='W47 old4fps replay,independent full17x17 anchored sample paths/all diagonal2fps points,restricted utility/matching,full old endpoints/rankings,posthoc fixed selected1s/3s tolerances and sampled original-frame review. No human review,full playback,independent final or85% achievement.')
    dump(target, result)
    print(json.dumps({k: v for k, v in result.items() if k not in
                      ['validations', 'raw_output_hashes', 'comparison_hashes', 'additional_receipts']}))


if __name__ == '__main__':
    main()
