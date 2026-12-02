"""Prepare posthoc largest gain/decline scenes without hiding matching ambiguity."""
import csv
import json
from analyze_run import make_strip
from frequency_assignment_bounds import assignment_bounds
from search import HERE, ROOT, sha, dump, match


def main():
    folder = HERE/'diagnostics/20261021_w58_tolerance_selection_v1'
    numeric = json.loads((folder/'full_numerical_validation.json').read_text(encoding='utf-8'))
    assert numeric['status'] == 'passed_numeric_only'
    assert all(sha(folder/n) == h for n, h in numeric['input_hashes'].items())
    protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'));items = {i['id']: i for i in protocol['inputs']}
    predictions = {(r['selection_tolerance_s'], r['video_id']): r['times_s']
                   for r in json.loads((folder/'selected_predictions.json').read_text(encoding='utf-8')) if r['policy'] == 'main'}
    with (folder/'selected_metrics.csv').open(encoding='utf-8-sig', newline='') as f:
        metrics = {(int(r['selection_tolerance_s']), r['video_id']): float(r['f1'])
                   for r in csv.DictReader(f) if r['policy'] == 'main' and int(r['evaluation_tolerance_s']) == 3}
    delta = {v: metrics[3, v]-metrics[1, v] for v in items}
    choices = [('largest_decline', min(delta, key=lambda v: (delta[v], v))),
               ('largest_gain', max(delta, key=lambda v: (delta[v], v)))]
    output = folder/'scene_review';output.mkdir(exist_ok=False);cases = []
    for category, vid in choices:
        item = items[vid];truth = [b['time_s'] for b in item['boundaries']]
        hits = {s: {g for g, j in match(predictions[s, vid], truth, 3)[0]} for s in [1, 3]}
        targets = sorted(hits[1]-hits[3] if category == 'largest_decline' else hits[3]-hits[1])
        assert targets, 'Preserve evidence if the declared nominal target selection is unavailable'
        index = targets[0];boundary = item['boundaries'][index];bounds = {}
        for selected in [1, 3]:
            pred = predictions[selected, vid]
            edges = [(j, g) for j, t in enumerate(pred) for g, x in enumerate(truth) if abs(t-x) <= 3+1e-9]
            result = assignment_bounds(len(pred), len(truth), edges, {index})
            bounds[str(selected)] = dict(minimum_hit=result['minimum_hits'], maximum_hit=result['maximum_hits'],
                                         nearby_predictions=[t for t in pred if abs(t-boundary['time_s']) <= 3+1e-9])
        assert sha(ROOT/item['video']) == item['video_sha256'] and sha(ROOT/item['label']) == item['label_sha256']
        image = output/(category+'.jpg')
        targets = make_strip(ROOT/item['video'], boundary['time_s'], image, boundary['raw_label'], duration=item['duration_s'])
        cases.append(dict(category=category, posthoc=True, video_id=vid, reference_index=index,
                          reference_time_s=boundary['time_s'], label=boundary['raw_label'],
                          before3s_video_f1=metrics[1, vid], after3s_video_f1=metrics[3, vid], video_f1_change=delta[vid],
                          selection='Largest/smallest main per-video3s F1 change,tie by video ID;first nominal changed reference.',
                          assignment_bounds_at_3s=bounds,
                          nominal_target_transition='loss' if category == 'largest_decline' else 'gain',
                          inference='Nominal reference assignment is not a certain gain/loss unless its maximum-matching bounds establish it.',
                          image=image.name, image_sha256=sha(image), nominal_frame_targets_s=targets,
                          source_video_sha256=item['video_sha256'], actual_agent_review_complete=False))
    dump(output/'cases.json', cases)
    dump(output/'preparation_receipt.json', dict(status='actual_agent_scene_review_pending', cases=2,
         numerical_validation_sha256=sha(folder/'full_numerical_validation.json'), cases_sha256=sha(output/'cases.json'),
         source_hashes={n: sha(HERE/n) for n in ['sample_motion_tolerance_selection_scenes.py', 'analyze_run.py', 'frequency_assignment_bounds.py', 'search.py']},
         human_review=False, full_video_playback=False, exact_decoder_pts_validated=False, paid_calls=0))
    print(json.dumps(dict(status='actual_agent_scene_review_pending', cases=2)), flush=True)


if __name__ == '__main__':main()
