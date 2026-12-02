"""Summarize existing development records; no inference, scoring or threshold search."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    data = json.loads(raw)
    baseline = {r['id']: r for r in data['baseline']['per_clip']}
    mobile = {r['id']: r for r in data['mobile']['per_clip']}
    assert baseline.keys() == mobile.keys()
    rows = []
    for video_id, before in baseline.items():
        after = mobile[video_id]
        assert before['references_s'] == after['references_s']
        a, b = before['metrics']['3'], after['metrics']['3']
        lost = sorted(set(after['missed_s']) - set(before['missed_s']))
        contexts = []
        for at in lost:
            near = min((abs(at - t) for t in after['predictions_s']), default=None)
            neighbor = min((abs(at - t) for t in after['references_s'] if t != at), default=None)
            contexts.append({'reference_s': at, 'nearest_mobile_prediction_distance_s': near,
                             'prediction_present_within_3s': near is not None and near <= 3,
                             'nearest_other_reference_distance_s': neighbor,
                             'interpretation': 'Geometric saved-record diagnostic only; does not identify NMS/model/label causality.'})
        rows.append({'video_id': video_id, 'baseline': a, 'mobile': b,
            'fp_reduction': a['fp'] - b['fp'], 'tp_change': b['tp'] - a['tp'],
            'newly_missed_saved_reference_times_s': lost, 'newly_missed_context': contexts,
            'recovered_saved_reference_times_s': sorted(set(before['missed_s']) - set(after['missed_s']))})
    checks = {}
    for method, values in [('baseline', baseline), ('mobile', mobile)]:
        for metric in ['tp', 'fp', 'fn']:
            checks[method + '_' + metric] = sum(r['metrics']['3'][metric] for r in values.values()) == data[method]['micro']['3'][metric]
    assert all(checks.values())
    ranked = sorted(rows, key=lambda r: r['mobile']['fp'], reverse=True)
    result = {'at': datetime.now(timezone.utc).isoformat(), 'kind': 'read_only_saved_record_error_audit',
        'source_sha256': sha, 'source': args.source.as_posix(),
        'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope': 'Previously exposed, consistency-selected human development16; +/-3s recorded matching. Counts/times copied and summarized, not a new model evaluation, inference or GT annotation. No threshold/model selection or sealed access.',
        'baseline_recorded': data['baseline']['micro']['3'], 'mobile_recorded': data['mobile']['micro']['3'],
        'per_video': rows, 'ranked_by_recorded_mobile_fp': [r['video_id'] for r in ranked],
        'top3_mobile_fp_share': sum(r['mobile']['fp'] for r in ranked[:3]) / data['mobile']['micro']['3']['fp'],
        'videos_losing_tp': [r['video_id'] for r in rows if r['tp_change'] < 0],
        'videos_gaining_tp': [r['video_id'] for r in rows if r['tp_change'] > 0],
        'newly_missed_reference_count': sum(len(r['newly_missed_saved_reference_times_s']) for r in rows),
        'recovered_reference_count': sum(len(r['recovered_saved_reference_times_s']) for r in rows),
        'newly_missed_without_mobile_prediction_within_3s': sum(not t['prediction_present_within_3s'] for r in rows for t in r['newly_missed_context']),
        'newly_missed_with_nearby_competing_prediction': sum(t['prediction_present_within_3s'] for r in rows for t in r['newly_missed_context']),
        'record_consistency_checks': checks,
        'next_hypothesis_not_result': 'Audit temporal neighborhoods of lost versus recovered references before adding a heavier representation. Aggregate unchanged TP can hide paired regressions. Preserve existing frozen thresholds; new model/label calls require allowed Gemini settings and remaining budget.',
        'model_calls': 0}
    assert hashlib.sha256(args.source.read_bytes()).hexdigest() == sha
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({k: result[k] for k in ['newly_missed_reference_count', 'recovered_reference_count', 'videos_losing_tp', 'videos_gaining_tp', 'top3_mobile_fp_share']}))


if __name__ == '__main__':
    main()
