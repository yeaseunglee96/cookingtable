"""Publish a verified descriptive tolerance supplement after actual sampled image review."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from frequency_assignment_bounds import assignment_bounds
from search import HERE, ROOT, sha, dump


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    folder = HERE/'diagnostics/20261021_w58_tolerance_selection_v1'
    target = folder/'publication_validation.json';assert not target.exists()
    p = read(folder/'protocol.json');producer = read(folder/'producer_validation.json');numeric = read(folder/'full_numerical_validation.json')
    assert producer['status'] == 'producer_complete_independent_checks_and_scene_review_pending'
    assert numeric['status'] == 'passed_numeric_only'
    assert (numeric['all_outer_query_configurations_replayed'], numeric['training_rankings_checked'], numeric['exact_rational_selected_choices_checked'], numeric['original_1s_selected_arrays_exact'], numeric['original_1s_count_rows_exact']) == (583168, 36448, 208, 832, 145792)
    assert 0 < numeric['selected_unique_utility_optima_checked'] <= 1664 and numeric['maximum_utility_gap'] <= 1e-9
    assert numeric['source_group_fold_assignment_checked']
    for proof in [producer, numeric]:
        key = 'output_hashes' if proof is producer else 'input_hashes'
        assert all(sha(folder/n) == h for n, h in proof[key].items())
    assert numeric['verifier_sha256'] == sha(HERE/'verify_motion_tolerance_selection.py')
    matching = read(folder/'selected_matching_validation.json')
    assert matching['status'] == 'passed_selected_matching_only' and matching['selected_metric_rows_checked'] == 3328 and matching['summary_rows_checked'] == 104
    assert sha(folder/'selected_matching_validation.json') == numeric['selected_matching_validation_sha256']
    assert all(sha(folder/n) == h for n, h in matching['input_hashes'].items())
    assert all(sha(HERE/n) == h for n, h in matching['source_hashes'].items())
    jobs = {}
    for name, status in [('20261021_w58_tolerance_selection_v1.json', 'producer_complete_independent_checks_and_scene_review_pending'),
                         ('20261021_w58_tolerance_numeric_v1.json', 'passed_numeric_only')]:
        path = HERE/'pipeline_receipts'/name;job = read(path);assert job['status'] == status and job['exit_code'] == 0
        assert all(sha(HERE/n) == h for n, h in job['source_hashes'].items())
        for field in ['stdout', 'stderr']:assert sha(HERE/job[field]) == job[field+'_sha256']
        jobs[name] = sha(path)
    continuation_path=HERE/'pipeline_receipts/20261021_w58_tolerance_checks_continuation_v1.json';continuation=read(continuation_path)
    assert continuation['status']=='independent_tolerance_checks_complete_actual_scene_review_pending' and len(continuation['completed_steps'])==2
    assert all(sha(HERE/n)==h for n,h in continuation['source_hashes'].items())
    for step in continuation['completed_steps']:
        assert step['exit_code']==0
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    jobs[continuation_path.name]=sha(continuation_path)
    source = HERE/'runs'/p['source_run'];assert sha(source/'publication_validation.json') == p['source_publication_sha256']
    assert all(sha(source/n) == h for n, h in p['source_artifact_hashes'].items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in p['inputs'])
    scene = folder/'scene_review';prep = read(scene/'preparation_receipt.json');cases = read(scene/'cases.json');observations = read(scene/'direct_observations.json')
    assert prep['status'] == 'actual_agent_scene_review_pending' and prep['numerical_validation_sha256'] == sha(folder/'full_numerical_validation.json')
    assert prep['cases_sha256'] == sha(scene/'cases.json') and all(sha(HERE/n) == h for n, h in prep['source_hashes'].items())
    assert len(cases) == len(observations) == 2 and {r['image'] for r in observations} == {r['image'] for r in cases}
    lookup = {r['image']: r for r in observations};items = {i['id']: i for i in p['inputs']}
    predictions = {(r['selection_tolerance_s'], r['video_id']): r['times_s'] for r in read(folder/'selected_predictions.json') if r['policy'] == 'main'}
    for case in cases:
        observation = lookup[case['image']]
        assert sha(scene/case['image']) == case['image_sha256'] == observation['image_sha256']
        assert observation['actual_agent_image_inspection'] and observation['observation'].strip()
        truth = [b['time_s'] for b in items[case['video_id']]['boundaries']]
        assert truth[case['reference_index']] == case['reference_time_s']
        for selected in [1, 3]:
            pred = predictions[selected, case['video_id']]
            edges = [(j, g) for j, t in enumerate(pred) for g, x in enumerate(truth) if abs(t-x) <= 3+1e-9]
            bound = assignment_bounds(len(pred), len(truth), edges, {case['reference_index']})
            saved = case['assignment_bounds_at_3s'][str(selected)]
            assert bound['minimum_hits'] == saved['minimum_hit'] and bound['maximum_hits'] == saved['maximum_hit']
    assert (scene/'review.md').is_file() and (folder/'README.md').is_file()
    marker = scene/'agent_review_complete.json';assert not marker.exists()
    dump(marker, dict(status='agent_sampled_frame_review_complete', cases=2, direct_case_inspections=2,
         image_hashes={c['image']: c['image_sha256'] for c in cases}, cases_sha256=sha(scene/'cases.json'),
         direct_observations_sha256=sha(scene/'direct_observations.json'), review_sha256=sha(scene/'review.md'),
         human_review=False, full_video_playback=False, exact_decoder_pts_validated=False, posthoc=True))
    artifacts = {x.relative_to(folder).as_posix(): sha(x) for x in folder.rglob('*') if x.is_file()}
    dump(target, dict(status='passed_numerics_and_sampled_agent_scenes', completed_utc=datetime.now(timezone.utc).isoformat(),
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         publisher_sha256=sha(Path(__file__)), artifact_hashes=artifacts, pipeline_receipt_hashes=jobs,
         actual_agent_scene_contexts=2, human_review=False, full_video_playback=False,
         completed_detector_benchmark=False, primary_1s_target_redefined=False, paid_calls=0,
         scope='Verified descriptive1s/3s training-selection supplement on published W58 curves. No new feature experiment,independent final data or85%achievement.'))
    print(json.dumps(dict(status='passed_numerics_and_sampled_agent_scenes', scene_contexts=2)), flush=True)


if __name__ == '__main__':main()
