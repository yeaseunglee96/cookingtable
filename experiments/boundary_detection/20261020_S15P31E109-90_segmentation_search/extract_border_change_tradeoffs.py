"""Three fixed-rule gain/loss GT cases; no detector or parameter selection."""
import argparse
import json
from pathlib import Path
import subprocess
from search import HERE, ROOT, sha, dump
from compare_runs import read_run
from analyze_run import make_strip


def main(run):
    folder = HERE/'runs'/run;out = folder/'recall_tradeoff_cases';out.mkdir(exist_ok=False)
    assert json.loads((folder/'standard_frame_review_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    before = HERE/'runs'/'20261020_wave42_joint_profiles32/j'
    _, items, old_rows, old_predictions = read_run(before)
    old = {r['video_id']: old_predictions[r['config_id'], r['video_id']] for r in old_rows if r['objective'] == 'boundary_f1'}
    sources = {n: sha(HERE/n) for n in ['extract_border_change_tradeoffs.py', 'compare_runs.py', 'analyze_run.py', 'search.py']}
    dump(out/'protocol.json', dict(execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes=sources, rule='For background/fixed gain and loss,and color/q95 loss: first(video_id,GTtime) with changed official1s hit and no old/new prediction within1s on the losing side. Fallback to first changed official hit if no strict case,explicitly marked.',
        scope='Deterministic posthoc original-frame QA of fixed published/current predictions;no new detector output or GT edits.', model_calls=0, paid_calls=0))
    result = []
    for name, short, direction, variant in [('background_gain', 'b', 'gain', 'background_border/fixed'),
            ('background_loss', 'b', 'loss', 'background_border/fixed'), ('color_loss', 'c', 'loss', 'color_border/q95')]:
        protocol, new_items, rows, predictions = read_run(folder/short)
        assert new_items == items and protocol['derived_saved_condition']['variant'] == variant
        current = {r['video_id']: predictions[r['config_id'], r['video_id']] for r in rows if r['objective'] == 'boundary_f1'}
        strict = [];fallback = []
        from search import match
        for vid in sorted(items):
            truth = [b['time_s'] for b in items[vid]['boundaries']]
            old_pairs, _ = match(old[vid], truth, 1);new_pairs, _ = match(current[vid], truth, 1)
            old_hits = {g for g, _ in old_pairs};new_hits = {g for g, _ in new_pairs}
            changed = new_hits-old_hits if direction == 'gain' else old_hits-new_hits
            for index in sorted(changed, key=lambda j: truth[j]):
                time = truth[index]
                losing = old[vid] if direction == 'gain' else current[vid]
                record = dict(video_id=vid, reference_index=index, reference_time_s=time,
                    old_hit=index in old_hits, new_hit=index in new_hits,
                    old_nearest_distance_s=min((abs(t-time) for t in old[vid]), default=None),
                    new_nearest_distance_s=min((abs(t-time) for t in current[vid]), default=None),
                    old_nearby_s=[t for t in old[vid] if abs(t-time) <= 10],
                    new_nearby_s=[t for t in current[vid] if abs(t-time) <= 10])
                fallback.append(record)
                if not losing or min(abs(t-time) for t in losing) > 1+1e-9:
                    strict.append(record)
        candidates = strict or fallback
        assert candidates, ('No changed official hit;report rather than fabricate', name)
        case = dict(candidates[0], name=name, direction=direction, variant=variant,
                    strict_no_losing_prediction_within1s=bool(strict), eligible_candidates=len(candidates))
        item = items[case['video_id']];ref = item['boundaries'][case['reference_index']]
        assert sha(ROOT/item['video']) == item['video_sha256'] and sha(ROOT/item['label']) == item['label_sha256']
        image = out/(name+'_'+case['video_id']+'.jpg')
        make_strip(ROOT/item['video'], case['reference_time_s'], image, ref['raw_label'])
        assert sha(ROOT/item['video']) == item['video_sha256']
        case.update(label=ref['raw_label'], image=image.name, image_sha256=sha(image), source_video_sha256=item['video_sha256'],
                    frame_targets_s=[max(0, case['reference_time_s']+d) for d in [-2, -1, -.5, 0, .5, 1, 2]],
                    status='sampled_agent_review_pending_not_human_reviewed')
        result.append(case);dump(out/'cases.json', result)
    assert len(result) == 3 and all(sha(HERE/n) == h for n, h in sources.items())
    dump(out/'receipt.json', dict(status='passed_agent_review_pending', cases=3, frame_target_requests=21,
        cases_sha256=sha(out/'cases.json'), source_hashes=sources, exact_decoded_timestamps_verified=False,
        scope='OpenCV seeking original-frame targets,not exact PTS or complete video playback. No model/API or GT edits.',
        model_calls=0, new_model_forwards=0, paid_calls=0))
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('run');args = parser.parse_args()
    target = HERE/'runs'/args.run/'recall_tradeoff_cases';existed = target.exists()
    try:
        main(args.run)
    except Exception as error:
        if not existed and target.exists():
            dump(target/'failure.json', dict(status='failed_preserve_partial_extraction', exception_type=type(error).__name__, message=str(error)))
        raise
