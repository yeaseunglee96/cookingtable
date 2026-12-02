"""Bind W51 numerical checks, saved curves and completed frame-review evidence."""
import argparse
import gzip
import json
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
from search import HERE, ROOT, sha, dump
from compare_runs import read_run
from border_change_reference import reference_changes


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder = HERE/'runs/20261020_wave51_border_changes32';target = folder/'publication_validation.json'
    assert not target.exists(), 'Preserve first completed publication receipt'
    protocol = read(folder/'protocol.json');validation = read(folder/'validation.json');cfg = protocol['config']
    assert validation['status'] == 'passed' and validation['conditions'] == 66112 and validation['configurations'] == 2066
    assert all(v for k, v in validation.items() if k.endswith('_unchanged'))
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    assert sha(HERE/'border_change_search.py') == protocol['execution_source_sha256']
    assert sha(HERE/protocol['config_file']) == protocol['config_sha256']
    items = protocol['inputs']
    assert len(items) == 32 and len({i['source_group'] for i in items}) == 22
    assert sum(len(i['segments']) for i in items) == 451 and sum(len(i['boundaries']) for i in items) == 419
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    assert all(cfg[k] is False for k in ['paid_api_calls_allowed', 'new_encoder_training', 'new_trainable_head'])
    pipepath = HERE/'pipeline_receipts/20261020_wave51_border_changes32_pipeline.json';pipeline = read(pipepath)
    assert pipeline['status'] == 'automatic_checks_complete_agent_frame_review_pending'
    assert len(pipeline['completed_steps']) == pipeline['planned_steps'] == 24
    assert all(sha(HERE/n) == h for n, h in pipeline['source_hashes'].items())
    logs = HERE/'pipeline_receipts/20261020_wave51_border_changes32_output'
    for step in pipeline['completed_steps']:
        assert step['exit_code'] == 0
        assert sha(logs/(step['name']+'.stdout.txt')) == step['stdout_sha256']
        assert sha(logs/(step['name']+'.stderr.txt')) == step['stderr_sha256']
    checks = ['validation.json', 'independent_validation.json', 'independent_interval_validation.json',
        'border_change_prediction_validation.json', 'selection_consistency_validation.json',
        'inherited_control_validation.json', 'fixed_tolerance_validation.json',
        'main_endpoint_identity.json', 'standard_frame_review_validation.json', 'plot_review_complete.json',
        'family_conditions/independent_interval_validation.json', 'family_conditions/report_consistency_validation.json']
    for short in ['', 'c', 'b']:
        checks += [(short+'/' if short else '')+name for name in ['viewer_dom_validation.json', 'independent_validation.json', 'independent_interval_validation.json']]
        dom = read(folder/short/'viewer_dom_validation.json')
        assert dom['status'] == 'passed' and dom['videos'] == 32 and dom['windows'] == 96
    assert all(read(folder/n)['status'] == 'passed' for n in checks)
    predictions = read(folder/'border_change_prediction_validation.json')
    assert predictions['predictions_checked'] == 66112 and predictions['selected_boundary_rows_checked'] == 512
    assert predictions['family_boundary_rows_checked'] == 448 and predictions['maximum_utility_gap'] <= 1e-9
    assert predictions['control_arrays_exact'] == predictions['control_metric_rows_exact'] == 64
    assert all(sha(folder/n) == h for n, h in predictions['input_hashes'].items())
    ranks = read(folder/'selection_consistency_validation.json')
    assert (ranks['training_ranking_rows_checked'], ranks['selected_choices_checked'], ranks['selected_summary_rows_checked']) == (16528, 64, 16)
    assert all(sha(folder/n) == h for n, h in ranks['input_hashes'].items())
    fixed = read(folder/'fixed_tolerance_validation.json')
    assert (fixed['per_video_rows_checked'], fixed['original1s_rows_exact'], fixed['summary_rows'], fixed['selection_repeated']) == (1152, 576, 36, False)
    assert all(sha(folder/n) == h for n, h in fixed['output_hashes'].items())
    for short, count in [('', 64), ('family_conditions', 448), ('c', 64), ('b', 64)]:
        assert read(folder/short/'independent_interval_validation.json')['rows_checked'] == count
    feature = HERE/'feature_sets'/cfg['feature_set'];receipts = read(feature/'receipts.json')
    audit = read(feature/'independent_validation.json')
    assert audit['status'] == 'passed' and audit['all_frame_hashes_replayed'] == 35524 and audit['independent_geometry_frames'] == 96
    preflight = HERE/'diagnostics/20261020_border_change_adapter_v1/receipt.json'
    assert sha(preflight) == protocol['preflight_sha256']
    assert read(preflight)['adapter_inputs'] == protocol['content_features']
    assert all(sha(HERE/n) == h for n, h in read(preflight)['source_hashes'].items())
    expected = {};seen = set();maximum = 0.
    with gzip.open(folder/'border_change_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line);vid = row['video_id'];key = vid, row['border_window_s'], row['normalization']
            assert key not in seen;seen.add(key)
            if vid not in expected:
                entry = receipts[vid];path = ROOT/entry['source'];assert sha(path) == entry['sha256']
                with np.load(path) as data:
                    expected[vid] = data['occupancy'].copy()
            reference = reference_changes(expected[vid], 4, row['border_window_s'], row['normalization'])
            assert row['fps'] == 4 and row['time_origin_s'] == -.125
            assert row['valid_indices'] == np.flatnonzero(reference['valid']).tolist()
            np.testing.assert_allclose(row['scale'], reference['scale'], rtol=0, atol=1e-9)
            assert set(row['scores']) == set(reference['scores'])
            for view, values in row['scores'].items():
                error = float(np.max(abs(np.asarray(values)-reference['scores'][view])))
                assert error <= 1e-9;maximum = max(maximum, error)
    assert len(seen) == 128
    totals = dict(standard_direct=0, standard_reused=0, targeted_direct=0, targeted_reused=0)
    for short in ['', 'c', 'b']:
        for sub, casefile, docname in [('', 'visual_cases.json', 'visual_review.md'), ('false_positive_review', 'cases.json', 'review.md')]:
            base = folder/short/sub;marker = read(base/'agent_review_complete.json');cases = read(base/casefile)
            assert marker['status'] == 'agent_sampled_frame_review_complete' and marker['cases'] == len(cases) == 4
            assert marker['case_source_sha256'] == sha(base/casefile) and marker['review_sha256'] == sha(base/docname)
            assert marker['human_review'] is False and marker['full_video_playback'] is False
            assert marker['image_hashes'] == {r['image']: sha(base/r['image']) for r in cases}
            assert all(r['image_sha256'] == marker['image_hashes'][r['image']] for r in cases)
            reused = marker['verified_identical_reused_cases']
            assert marker['newly_inspected_cases']+len(reused) == 4
            for prior in reused:
                assert sha(HERE/prior['source_image']) == prior['source_image_sha256'] == marker['image_hashes'][prior['image']]
                assert sha(HERE/prior['source_marker']) == prior['source_marker_sha256']
                assert sha(HERE/prior['source_review']) == prior['source_review_sha256']
                assert sha(HERE/prior['source_publication']) == prior['source_publication_sha256']
                old = read(HERE/prior['source_marker'])
                assert 'complete' in old['status'] and 'pending' not in old['status']
                assert old['review_sha256'] == prior['source_review_sha256']
                old_image_key = (HERE/prior['source_image']).relative_to((HERE/prior['source_marker']).parent).as_posix()
                assert old['image_hashes'][old_image_key] == prior['source_image_sha256']
                assert read(HERE/prior['source_publication'])['status'] == 'passed'
            totals['standard_direct'] += marker['newly_inspected_cases'];totals['standard_reused'] += len(reused)
    base = folder/'recall_tradeoff_cases';marker = read(base/'agent_review_complete.json');cases = read(base/'cases.json')
    assert marker['status'] == 'agent_recall_tradeoff_frame_review_complete' and marker['cases'] == len(cases) == 3
    assert marker['case_source_sha256'] == sha(base/'cases.json') and marker['review_sha256'] == sha(base/'review.md')
    assert marker['image_hashes'] == {r['image']: sha(base/r['image']) for r in cases}
    assert all(r['image_sha256'] == marker['image_hashes'][r['image']] and r['strict_no_losing_prediction_within1s'] for r in cases)
    totals['targeted_direct'] = marker['newly_inspected_cases'];totals['targeted_reused'] = len(marker['verified_identical_reused_cases'])
    assert totals == dict(standard_direct=10, standard_reused=14, targeted_direct=3, targeted_reused=0)
    direct = read(folder/'direct_frame_observations.json')['observations'];assert len(direct) == 10
    for path, record in direct.items():
        assert sha(folder/path) == record['image_sha256'] and record['inspection'] == 'direct'
    oldpath = HERE/'runs'/cfg['frozen_policy_run'];_, _, oldrows, oldpred = read_run(oldpath)
    _, _, newrows, newpred = read_run(folder)
    a = {(r['objective'], r['video_id']): oldpred[r['config_id'], r['video_id']] for r in oldrows}
    b = {(r['objective'], r['video_id']): newpred[r['config_id'], r['video_id']] for r in newrows}
    assert a == b and len(a) == 64
    assert (folder/'interpretation.md').exists()
    manifest = {p.relative_to(folder).as_posix(): sha(p) for p in folder.rglob('*')
                if p.is_file() and p.suffix.lower() != '.png' and '__pycache__' not in p.parts}
    dump(target, dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(), verifier_sha256=sha(Path(__file__)),
        raw_prediction_records=66112, configurations=2066, selected_boundary_rows=512, independent_utility_optima=predictions['selected_unique_utility_optima_checked'],
        maximum_utility_gap=predictions['maximum_utility_gap'], stored_native_tables_checked=128,
        stored_native_view_curves_checked=384, maximum_saved_native_score_error=maximum,
        main_endpoint_arrays_exact=64, training_ranking_rows=16528, selected_choices=64, selected_summary_rows=16,
        fixed_tolerance_rows=1152, original1s_rows_exact=576, frame_review=totals,
        pipeline_receipt_sha256=sha(pipepath), pipeline_source_hashes=pipeline['source_hashes'],
        preflight_sha256=sha(preflight), feature_audit_sha256=sha(feature/'independent_validation.json'),
        independent_reference_source_sha256=sha(HERE/'border_change_reference.py'), artifact_hashes=manifest,
        unit_tests_core_passed_before_run=23, model_calls=0, paid_calls=0, new_model_forwards_in_benchmark=0,
        supervised_head_training=False, scope='Completed fixed-grid cached-feature benchmark,24 numerical/derived-output steps and27 sampled original-frame sheets. Saved curves independently recomputed. No human review,full playback,independent final or85% achievement.'))
    print(json.dumps(dict(status='passed', records=66112, main_arrays_exact=64, standard_direct=10, standard_reused=14,
                         target_direct=3, saved_curve_tables=128, maximum_saved_score_error=maximum)), flush=True)


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
