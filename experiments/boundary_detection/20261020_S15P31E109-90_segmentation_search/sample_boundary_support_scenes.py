"""Prepare deterministic posthoc score-support bottleneck scenes;actual agent observations remain pending."""
import json
from pathlib import Path
import subprocess
from analyze_run import make_strip
from search import HERE, ROOT, sha, dump


def main():
    source = HERE/'diagnostics/20261021_w57_boundary_support_v1'
    receipt = json.loads((source/'receipt.json').read_text(encoding='utf-8'))
    assert receipt['status'] == 'passed_posthoc_score_support_diagnostic_only'
    assert all(sha(source/n) == v for n, v in receipt['outputs'].items())
    assert all(sha(HERE/n) == v for n, v in receipt['source_hashes'].items())
    rows = json.loads((source/'per_boundary.json').read_text(encoding='utf-8'))
    run = HERE/'runs/20261021_wave57_temporal_boundaries32'
    protocol = json.loads((run/'protocol.json').read_text(encoding='utf-8'))
    items = {i['id']: i for i in protocol['inputs']}
    target = HERE/'diagnostics/20261021_w57_support_scenes_v1';target.mkdir(exist_ok=False)
    cases = []
    for category in ['all_nearby_scores_at_or_below_floor','positive_candidate_without_selected_neighbor']:
        candidates = [r for r in rows if r['policy']=='main' and r['state']==category and r['maximum_hit']==0]
        case = min(candidates, key=lambda r: (r['video_id'], r['reference_index']))
        item = items[case['video_id']]
        assert sha(ROOT/item['video']) == item['video_sha256'] and sha(ROOT/item['label']) == item['label_sha256']
        image = target/(category+'.jpg')
        times = make_strip(ROOT/item['video'], case['time_s'], image, case['label'], duration=item['duration_s'])
        cases.append(dict(**case, image=image.name, image_sha256=sha(image), nominal_frame_targets_s=times,
                          video_sha256=item['video_sha256'], actual_agent_review_complete=False))
    dump(target/'cases.json', cases)
    dump(target/'preparation_receipt.json', dict(status='actual_agent_frame_review_pending',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={n: sha(HERE/n) for n in ['sample_boundary_support_scenes.py', 'analyze_run.py']},
         support_receipt_sha256=sha(source/'receipt.json'), cases_sha256=sha(target/'cases.json'),
         selection='First video ID/reference index per below-floor or positive-but-unselected-neighbor class in W57/main;maximum target hit0 across all maximum matchings;posthoc, fixed before viewing.',
         cases=2, human_review=False, full_video_playback=False, exact_decoder_pts_validated=False,
         detector_benchmark_run=False, paid_calls=0))
    print(json.dumps(dict(status='actual_agent_frame_review_pending', cases=2)), flush=True)


if __name__ == '__main__':main()
