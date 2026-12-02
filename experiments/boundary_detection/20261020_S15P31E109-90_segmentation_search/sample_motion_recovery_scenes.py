"""Prepare deterministic posthoc gain/loss scenes;actual agent observations remain pending."""
import json
from pathlib import Path
import subprocess
from analyze_run import make_strip
from search import HERE, ROOT, sha, dump


def main():
    source = HERE/'diagnostics/20261021_w58_boundary_recoveries_v1'
    receipt = json.loads((source/'receipt.json').read_text(encoding='utf-8'))
    assert receipt['status'] == 'passed_posthoc_diagnostic_only'
    assert all(sha(source/n) == v for n, v in receipt['outputs'].items())
    assert all(sha(HERE/n) == v for n, v in receipt['input_hashes'].items())
    rows = json.loads((source/'boundary_transitions.json').read_text(encoding='utf-8'))
    run = HERE/'runs/20261021_wave58_motion_boundaries32'
    protocol = json.loads((run/'protocol.json').read_text(encoding='utf-8'))
    items = {i['id']: i for i in protocol['inputs']}
    target = HERE/'diagnostics/20261021_w58_transition_scenes_v1';target.mkdir(exist_ok=False)
    cases = []
    for category in ['certain_recovery', 'certain_loss']:
        candidates = [r for r in rows if r['after'].endswith('/r') and r['category'] == category]
        case = min(candidates, key=lambda r: (r['video_id'], r['reference_index']))
        item = items[case['video_id']]
        assert sha(ROOT/item['video']) == item['video_sha256'] and sha(ROOT/item['label']) == item['label_sha256']
        image = target/(category+'.jpg')
        times = make_strip(ROOT/item['video'], case['reference_time_s'], image, case['label'], duration=item['duration_s'])
        cases.append(dict(**case, image=image.name, image_sha256=sha(image), nominal_frame_targets_s=times,
                          video_sha256=item['video_sha256'], actual_agent_review_complete=False))
    dump(target/'cases.json', cases)
    dump(target/'preparation_receipt.json', dict(status='actual_agent_frame_review_pending',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={n: sha(HERE/n) for n in ['sample_motion_recovery_scenes.py', 'analyze_run.py']},
         transition_receipt_sha256=sha(source/'receipt.json'), cases_sha256=sha(target/'cases.json'),
         selection='First video ID/reference index per certain recovery/loss in W58/r versus W56/r;posthoc, fixed before viewing.',
         cases=2, human_review=False, full_video_playback=False, exact_decoder_pts_validated=False,
         detector_benchmark_run=False, paid_calls=0))
    print(json.dumps(dict(status='actual_agent_frame_review_pending', cases=2)), flush=True)


if __name__ == '__main__':main()
