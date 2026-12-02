"""Bind completed W48 numerical checks,retained correction and actual frame QA."""
from datetime import datetime, timezone
import json
from pathlib import Path
from search import HERE, ROOT, sha, dump


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder = HERE/'runs/20261020_wave48_paired_profiles32'
    target = folder/'publication_validation.json'; assert not target.exists()
    protocol = read(folder/'protocol.json'); validation = read(folder/'validation.json')
    assert validation['status'] == 'passed' and validation['conditions'] == 129152
    assert all(validation[k] for k in validation if k.endswith('_unchanged'))
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    assert sha(HERE/protocol['config_file']) == protocol['config_sha256']
    items = protocol['inputs']; assert len(items) == 32 and len({r['source_group'] for r in items}) == 22
    assert sum(len(r['boundaries']) for r in items) == 419 and sum(len(r['segments']) for r in items) == 451
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items)
    assert all(protocol['config'][k] is False for k in ['paid_api_calls_allowed', 'new_encoder_training', 'new_trainable_head'])
    main_state = read(folder/'postprocess_state.json'); extra_state = read(folder/'extra_postprocess_state.json')
    assert main_state['status'] == 'automatic_checks_complete_agent_frame_review_pending' and main_state['producer_exit_code'] == 0
    assert extra_state['status'] == 'automatic_extra_complete_agent_review_pending' and extra_state['supervisor_exit_code'] == 0
    assert len(main_state['completed_steps']) == 7 and len(extra_state['completed_steps']) == 22
    for state, logs in [(main_state, 'postprocess_output'), (extra_state, 'extra_postprocess_output')]:
        assert all(sha(HERE/n) == h for n, h in state['postprocess_source_hashes'].items())
        for step in state['completed_steps']:
            assert step['exit_code'] == 0
            assert sha(folder/logs/(step['name']+'.stdout.txt')) == step['stdout_sha256']
            assert sha(folder/logs/(step['name']+'.stderr.txt')) == step['stderr_sha256']
    paths = ['validation.json', 'independent_validation.json', 'independent_interval_validation.json',
             'profile_membership_validation.json', 'inherited_control_validation.json',
             'endpoint_replay_validation_v2.json', 'endpoint_replay_v2_pipeline.json',
             'selection_consistency_validation.json', 'family_conditions/independent_interval_validation.json',
             'family_conditions/report_consistency_validation.json', 'viewer_dom_validation.json']
    for sub in ['c', 'd']:
        paths += [sub+'/'+n for n in ['validation.json', 'independent_validation.json', 'independent_interval_validation.json', 'viewer_dom_validation.json']]
    for n in paths: assert read(folder/n)['status'] == 'passed'
    membership = read(folder/'profile_membership_validation.json'); curves = membership['curve_validation']
    assert (membership['predictions_checked'], membership['total_selected_boundary_rows_checked'], membership['selected_utility_optima_checked']) == (129152, 448, 384)
    assert membership['maximum_utility_gap'] <= 1e-12
    assert (curves['curves_checked'], curves['candidate_positions_checked'], curves['native_distance_samples_checked'], curves['old_joint75_curves_exact']) == (3072, 660312, 2304, 512)
    assert curves['maximum_sample_ratio_error'] <= 5e-8 and curves['maximum_interpolation_error'] <= 1e-12
    old = read(folder/'endpoint_replay_validation.json'); replay = read(folder/'endpoint_replay_validation_v2.json')
    assert old['selected_choices_exact'] == 24  # Retained inaccurate metadata,not authoritative count.
    assert (replay['prediction_arrays_exact'], replay['validation_metric_rows_exact'], replay['training_aggregate_rows_exact'], replay['selected_choices_exact']) == (21504, 21504, 5376, 8)
    assert read(folder/'endpoint_replay_v1_metadata_correction_plan.json')['original_receipt_sha256'] == sha(folder/'endpoint_replay_validation.json')
    selection = read(folder/'selection_consistency_validation.json')
    assert (selection['training_ranking_rows_checked'], selection['selected_choices_checked'], selection['selected_summary_rows_checked']) == (32288, 56, 14)
    for sub, count in [('', 64), ('c', 64), ('d', 64), ('family_conditions', 384)]:
        assert read(folder/sub/'independent_interval_validation.json')['rows_checked'] == count
    for sub in ['', 'c', 'd']:
        dom = read(folder/sub/'viewer_dom_validation.json'); assert dom['videos'] == 32 and dom['windows'] == 96
    reviews = [('', 'visual_cases.json', 'visual_review.md'), ('false_positive_review', 'cases.json', 'review.md'),
               ('c', 'visual_cases.json', 'visual_review.md'), ('c/false_positive_review', 'cases.json', 'review.md'),
               ('d', 'visual_cases.json', 'visual_review.md'), ('d/false_positive_review', 'cases.json', 'review.md'),
               ('recall_tradeoff_cases', 'cases.json', 'review.md')]
    standard_new = standard_reuse = targeted_new = 0
    for sub, metadata, review in reviews:
        base = folder/sub; r = read(base/'agent_review_complete.json'); cases = read(base/metadata)
        assert r['status'] == 'agent_sampled_frame_review_complete' and r['human_review'] is False and r['full_video_playback'] is False
        assert r['case_metadata_sha256'] == sha(base/metadata) and r['review_sha256'] == sha(base/review)
        assert r['cases'] == len(cases) == (3 if sub == 'recall_tradeoff_cases' else 4)
        assert r['image_hashes'] == {case['image']: sha(base/case['image']) for case in cases}
        assert all(case['image_sha256'] == r['image_hashes'][case['image']] for case in cases)
        for e in r.get('evidence', []):
            assert r['image_hashes'][e['image']] == e['image_sha256']
            if e['mode'] == 'verified_identical_prior_visual_review_reused':
                prior = HERE/e['prior_receipt']; p = read(prior)
                assert sha(prior) == e['prior_receipt_sha256'] and p['status'] == 'agent_sampled_frame_review_complete'
                assert sha(HERE/e['prior_review']) == e['prior_review_sha256'] == p['review_sha256']
                image = HERE/e['prior_image']; assert sha(image) == e['image_sha256'] == p['image_hashes'][image.relative_to(prior.parent).as_posix()]
        if sub == 'recall_tradeoff_cases': targeted_new += r['newly_inspected']
        else:
            standard_new += r['newly_inspected']; standard_reuse += r['verified_identical_reused']
        paths += [(sub+'/' if sub else '')+n for n in ['agent_review_complete.json', metadata, review]]
    assert (standard_new, standard_reuse, targeted_new) == (12, 12, 3)
    paths += ['postprocess_state.json', 'extra_postprocess_state.json', 'endpoint_replay_validation.json',
              'endpoint_replay_v1_metadata_correction_plan.json', 'family_conditions/inspection_exports.json',
              'recall_tradeoff_cases/receipt.json', 'interpretation.md']
    raw = ['protocol.json', 'configurations.json', 'predictions.jsonl.gz', 'directed_score_curves.jsonl.gz',
           'per_video_scores.csv', 'crossfit_summary.json', 'crossfit_per_video_scores.csv', 'selected_by_fold.json',
           'family_conditions/summary.json', 'family_conditions/crossfit_per_video_scores.csv', 'family_conditions/predictions.jsonl.gz']
    raw += [f'outer_fold_{fold}_selection_scores.csv' for fold in range(4)]
    comparison_names = ['cmp_joint75_'+name for name in protocol['config']['paired_reference_methods']] + ['cmp_paired3_groupmean']
    additional = ['pipeline_receipts/20261020_wave48_preparation_validation.json', 'diagnostics/20261020_paired_loader_v1/validation.json',
                  'pipeline_receipts/20261020_paired_initial_pipeline.json', 'pipeline_receipts/20261020_paired_terminal_validation.json',
                  'pipeline_receipts/20261020_wave48_remote_sync_validation.json']
    assert read(HERE/additional[0])['tests'] == 172
    receipt = dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(), verifier_sha256=sha(Path(__file__)),
        raw_prediction_records=129152, main_selected_boundary_rows=64, conditional_selected_boundary_rows=384,
        selected_utility_optima_checked=384, maximum_utility_gap=membership['maximum_utility_gap'],
        curves_checked=3072, interpolated_positions_checked=660312, native_feature_distance_samples_checked=2304,
        endpoint_arrays_and_metric_rows_exact=21504, endpoint_training_aggregates_exact=5376, endpoint_choices_exact=8,
        retained_v1_metadata_error=True, authoritative_endpoint_receipt='endpoint_replay_validation_v2.json',
        training_ranking_rows_audited=32288, selected_choices_audited=56, selected_summary_rows_audited=14,
        unit_tests_passed_before_run=172, newly_inspected_standard_sheets=standard_new,
        verified_identical_reused_standard_cases=standard_reuse, newly_inspected_targeted_sheets=targeted_new,
        validations={n: sha(folder/n) for n in paths}, raw_output_hashes={n: sha(folder/n) for n in raw},
        comparison_hashes={n: sha(folder/'family_conditions'/n/'paired_uncertainty.json') for n in comparison_names},
        additional_receipts={n: sha(HERE/n) for n in additional}, qa_plan_sha256=sha(HERE/'PAIRED_REVIEW_PLAN.md'),
        producer_exit_code=0, paid_calls=0, new_model_forwards_in_benchmark=0, supervised_head_training=False,
        scope='W48 saved-output constraints,independent selected matching/utility,sampled direct per-reference distances/aggregation,all interpolation,complete joint75 replay,rankings and actual sampled-frame QA. Original v1 count metadata error retained and separately corrected. No independent final,human review,full playback or85% achievement.')
    dump(target, receipt); print(json.dumps({k: v for k, v in receipt.items() if k not in ['validations', 'raw_output_hashes', 'comparison_hashes', 'additional_receipts']}))


if __name__ == '__main__': main()
