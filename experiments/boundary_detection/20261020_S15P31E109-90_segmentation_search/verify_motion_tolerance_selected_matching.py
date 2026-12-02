"""Independent NetworkX cardinality checks of every selected tolerance-policy row."""
import csv
import json
from pathlib import Path
from collections import defaultdict
from selected_tolerance_diagnostic import graph_count
from search import HERE, ROOT, sha, dump


def main():
    folder = HERE/'diagnostics/20261021_w58_tolerance_selection_v1'
    target = folder/'selected_matching_validation.json';assert not target.exists()
    p = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
    producer = json.loads((folder/'producer_validation.json').read_text(encoding='utf-8'))
    assert producer['status'] == 'producer_complete_independent_checks_and_scene_review_pending'
    assert all(sha(folder/n) == h for n, h in producer['output_hashes'].items())
    assert sha(folder/'protocol.json') == producer['protocol_sha256']
    items = {i['id']: i for i in p['inputs']}
    assert len(items) == 32 and all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    selected = json.loads((folder/'selected_predictions.json').read_text(encoding='utf-8'))
    arrays = {(r['policy'], r['selection_tolerance_s'], r['video_id']): r for r in selected}
    assert len(arrays) == len(selected) == 1664
    with (folder/'selected_metrics.csv').open(encoding='utf-8-sig', newline='') as f:rows = list(csv.DictReader(f))
    assert len(rows) == 3328
    seen = set();grouped = defaultdict(list)
    for row in rows:
        selection, tolerance = int(row['selection_tolerance_s']), int(row['evaluation_tolerance_s'])
        key = row['policy'], selection, row['video_id'];saved = arrays[key];item = items[row['video_id']]
        assert tolerance in [1, 3] and key+(tolerance,) not in seen;seen.add(key+(tolerance,))
        times = saved['times_s'];assert times == sorted(set(times)) and all(0 < t < item['duration_s'] for t in times)
        assert saved['cutset_id'] == row['cutset_id'] and saved['config_id'] == row['config_id']
        assert saved['outer_fold'] == int(row['outer_fold']) == p['fold_by_video'][item['id']]
        refs = [b['time_s'] for b in item['boundaries']]
        tp = graph_count(times, refs, tolerance);n, g = len(times), len(refs)
        expected = dict(tp=tp, fp=n-tp, fn=g-tp, n_pred=n, n_ref=g,
                        precision=tp/n if n else 0., recall=tp/g if g else 0.)
        precision, recall = expected['precision'], expected['recall']
        expected['f1'] = 2*precision*recall/(precision+recall) if precision+recall else 0.
        assert all(abs(float(row[k])-v) <= 1e-12 for k, v in expected.items())
        grouped[row['policy'], selection, tolerance].append(expected)
    summaries = json.loads((folder/'summary.json').read_text(encoding='utf-8'));assert len(summaries) == len(grouped) == 104
    for row in summaries:
        values = grouped[row['policy'], row['selection_tolerance_s'], row['evaluation_tolerance_s']];assert len(values) == 32
        total = {k: sum(r[k] for r in values) for k in ['tp', 'fp', 'fn', 'n_pred', 'n_ref']}
        precision = total['tp']/total['n_pred'] if total['n_pred'] else 0.
        recall = total['tp']/total['n_ref'];total.update(precision=precision, recall=recall,
                 f1=2*precision*recall/(precision+recall) if precision+recall else 0.)
        assert all(abs(row[k]-v) <= 1e-12 for k, v in total.items())
    dump(target, dict(status='passed_selected_matching_only', selected_arrays_checked=1664,
         selected_metric_rows_checked=3328, summary_rows_checked=104,
         input_hashes={n: sha(folder/n) for n in ['protocol.json', 'producer_validation.json', 'selected_predictions.json', 'selected_metrics.csv', 'summary.json']},
         source_hashes={n: sha(HERE/n) for n in ['verify_motion_tolerance_selected_matching.py', 'selected_tolerance_diagnostic.py', 'search.py']},
         training_selection_verified=False, all_query_configurations_verified=False, actual_scene_review_complete=False,
         paid_calls=0, scope='All selected1s/3s rows independently matched with NetworkX;training ranks,all candidate decodes and sampled scenes remain separate.'))
    print(json.dumps(dict(status='passed_selected_matching_only', rows=3328, summaries=104)), flush=True)


if __name__ == '__main__':main()
