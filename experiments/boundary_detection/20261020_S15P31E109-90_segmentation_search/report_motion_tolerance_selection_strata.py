"""Descriptive frequency/density and paired uncertainty for published tolerance selection."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import subprocess
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from frequency_assignment_bounds import assignment_bounds
from search import HERE, ROOT, sha, dump, table, match


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def summary(rows):
    tp = sum(r['tp'] for r in rows);n = sum(r['n_pred'] for r in rows);g = sum(r['n_ref'] for r in rows)
    minutes = sum(r['duration_s'] for r in rows)/60
    return dict(videos=len(rows), tp=tp, fp=n-tp, fn=g-tp, n_pred=n, n_ref=g,
                precision=tp/n if n else 0., recall=tp/g if g else 0., f1=2*tp/(n+g) if n+g else 0.,
                f1_macro_video=float(np.mean([r['f1'] for r in rows])),
                fp_per_minute=(n-tp)/minutes, predictions_per_minute=n/minutes,
                predicted_to_reference_ratio=n/g if g else 0.)


def main():
    source = HERE/'diagnostics/20261021_w58_tolerance_selection_v1'
    publication = read(source/'publication_validation.json')
    assert publication['status'] == 'passed_numerics_and_sampled_agent_scenes'
    names = ['protocol.json', 'selected_predictions.json', 'selected_metrics.csv', 'summary.json']
    hashes = {n: sha(source/n) for n in names}
    assert all(publication['artifact_hashes'][n] == h for n, h in hashes.items())
    p = read(source/'protocol.json');items = {i['id']: i for i in p['inputs']}
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    norm = lambda s: ' '.join(s.lower().split())
    frequency = Counter(norm(s['label']) for i in items.values() for s in i['segments'])
    assert sum(frequency.values()) == 451 and sum(len(i['boundaries']) for i in items.values()) == 419
    bucket = lambda n: 'singleton' if n == 1 else '2_to_4' if n < 5 else 'at_least_5'
    arrays = {(r['policy'], r['selection_tolerance_s'], r['video_id']): r['times_s'] for r in read(source/'selected_predictions.json')}
    with (source/'selected_metrics.csv').open(encoding='utf-8-sig', newline='') as f:raw = list(csv.DictReader(f))
    output = HERE/'diagnostics/20261021_motion_tolerance_selection_strata_v1';output.mkdir(exist_ok=False)
    per_video = [];by_frequency = []
    for row in raw:
        scope = row['policy'];selected = int(row['selection_tolerance_s']);tolerance = int(row['evaluation_tolerance_s'])
        vid = row['video_id'];item = items[vid];pred = arrays[scope, selected, vid];truth = [b['time_s'] for b in item['boundaries']]
        pairs, _ = match(pred, truth, tolerance);hits = {g for g, j in pairs};assert len(hits) == int(row['tp'])
        rate = len(truth)*60/item['duration_s'];density = 'under_2_per_min' if rate < 2 else '2_to_4_per_min' if rate < 4 else 'at_least_4_per_min'
        base = dict(policy=scope, selection_tolerance_s=selected, evaluation_tolerance_s=tolerance,
                    video_id=vid, source_group=item['source_group'])
        per_video.append(dict(**base, density_bucket=density, duration_s=item['duration_s'], human_boundaries_per_min=rate,
                              **{k: float(row[k]) for k in ['tp', 'fp', 'fn', 'n_pred', 'n_ref', 'precision', 'recall', 'f1']}))
        edges = [(j, g) for j, t in enumerate(pred) for g, x in enumerate(truth) if abs(t-x) <= tolerance+1e-9]
        for label_bucket in ['singleton', '2_to_4', 'at_least_5']:
            targets = {j for j, b in enumerate(item['boundaries']) if bucket(frequency[norm(b['raw_label'])]) == label_bucket}
            bounds = assignment_bounds(len(pred), len(truth), edges, targets) if targets else dict(tp=len(hits), minimum_hits=0, maximum_hits=0)
            nominal = len(hits & targets);assert bounds['tp'] == len(hits) and bounds['minimum_hits'] <= nominal <= bounds['maximum_hits']
            by_frequency.append(dict(**base, frequency_bucket=label_bucket, n_ref=len(targets), nominal_tp=nominal,
                                     minimum_tp=bounds['minimum_hits'], maximum_tp=bounds['maximum_hits']))
    assert len(per_video) == 3328 and len(by_frequency) == 9984
    keys = sorted({(r['policy'], r['selection_tolerance_s'], r['evaluation_tolerance_s']) for r in per_video})
    assert len(keys) == 104
    density_rows = [];frequency_rows = []
    for scope, selected, tolerance in keys:
        common = dict(policy=scope, selection_tolerance_s=selected, evaluation_tolerance_s=tolerance)
        for density in ['under_2_per_min', '2_to_4_per_min', 'at_least_4_per_min']:
            rows = [r for r in per_video if (r['policy'], r['selection_tolerance_s'], r['evaluation_tolerance_s'], r['density_bucket']) == (scope, selected, tolerance, density)]
            assert rows;density_rows.append(dict(**common, density_bucket=density, **summary(rows)))
        for label_bucket, expected in [('singleton', 107), ('2_to_4', 102), ('at_least_5', 210)]:
            rows = [r for r in by_frequency if (r['policy'], r['selection_tolerance_s'], r['evaluation_tolerance_s'], r['frequency_bucket']) == (scope, selected, tolerance, label_bucket)]
            n = sum(r['n_ref'] for r in rows);assert len(rows) == 32 and n == expected
            counts = {k: sum(r[k] for r in rows) for k in ['nominal_tp', 'minimum_tp', 'maximum_tp']}
            frequency_rows.append(dict(**common, frequency_bucket=label_bucket, n_ref=n, **counts,
                                      recall=counts['nominal_tp']/n, minimum_recall=counts['minimum_tp']/n, maximum_recall=counts['maximum_tp']/n))
    assert len(density_rows) == len(frequency_rows) == 312
    groups = sorted({i['source_group'] for i in items.values()});rng = np.random.default_rng(90)
    sample = rng.integers(0, len(groups), size=(10000, len(groups)));bootstrap = []
    for scope in sorted({r['policy'] for r in per_video}):
        for tolerance in [1, 3]:
            estimates = [];points = []
            for selected in [1, 3]:
                rows = [r for r in per_video if (r['policy'], r['selection_tolerance_s'], r['evaluation_tolerance_s']) == (scope, selected, tolerance)]
                assert len(rows) == 32
                stats = np.asarray([[sum(r[k] for r in rows if r['source_group'] == group) for k in ['tp', 'n_pred', 'n_ref']] for group in groups])
                resampled = stats[sample].sum(axis=1);total = stats.sum(axis=0)
                estimates.append(2*resampled[:, 0]/np.maximum(1, resampled[:, 1]+resampled[:, 2]));points.append(2*total[0]/(total[1]+total[2]))
            difference = estimates[1]-estimates[0];low, high = np.quantile(difference, [.025, .975])
            bootstrap.append(dict(policy=scope, evaluation_tolerance_s=tolerance, difference_3s_selected_minus_1s_selected=points[1]-points[0],
                                  descriptive_low=float(low), descriptive_high=float(high), groups=22, bootstrap_replicates=10000, seed=90))
    assert len(bootstrap) == 52
    table(output/'per_video.csv', per_video);table(output/'density_summary.csv', density_rows)
    table(output/'frequency_per_video.csv', by_frequency);table(output/'frequency_summary.csv', frequency_rows)
    table(output/'paired_descriptive_bootstrap.csv', bootstrap)
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharey='row')
    for col, tolerance in enumerate([1, 3]):
        for selected, offset, color in [(1, -.18, '#3768a8'), (3, .18, '#ce7a2b')]:
            rows = [r for r in density_rows if (r['policy'], r['selection_tolerance_s'], r['evaluation_tolerance_s']) == ('main', selected, tolerance)]
            axes[0, col].bar(np.arange(3)+offset, [r['f1'] for r in rows], .34, color=color, label=str(selected)+'s-selected')
            rows = [r for r in frequency_rows if (r['policy'], r['selection_tolerance_s'], r['evaluation_tolerance_s']) == ('main', selected, tolerance)]
            point = np.asarray([r['recall'] for r in rows]);low = np.asarray([r['minimum_recall'] for r in rows]);high = np.asarray([r['maximum_recall'] for r in rows])
            axes[1, col].bar(np.arange(3)+offset, point, .34, color=color, yerr=np.vstack([point-low, high-point]), capsize=4)
        axes[0, col].set_title('Evaluation tolerance: '+str(tolerance)+'s');axes[0, col].set_xticks(range(3), ['<2/min', '2-4/min', '>=4/min'])
        axes[1, col].set_xticks(range(3), ['1 occurrence\n107 boundaries', '2-4 occurrences\n102 boundaries', '>=5 occurrences\n210 boundaries'])
        axes[0, col].legend();axes[0, col].set_xlabel('Human boundary density');axes[1, col].set_xlabel('Exact label-string frequency')
        for ax in axes[:, col]:ax.set_ylim(0, 1);ax.grid(axis='y', alpha=.2);ax.set_axisbelow(True)
    axes[0, 0].set_ylabel('Micro boundary F1');axes[1, 0].set_ylabel('Nominal boundary recall')
    fig.suptitle('Same human splits: separately selected main policies', fontsize=15)
    fig.text(.5, .015, 'Bottom error bars: maximum-matching assignment range,not statistical confidence. Development-exposed32videos/22groups.', ha='center', fontsize=9)
    fig.tight_layout(rect=[0, .035, 1, .95]);fig.savefig(output/'main_density_frequency.png', dpi=150);plt.close(fig)
    text = ['# Tolerance-selection frequency and density report', '',
            'Published saved policies only,no new settings or detector. Same451human segments/419boundaries. Exact label strings are descriptive frequency groups,not a semantic ontology. Unmatched cuts lack action-class predictions,so class precision/F1 cannot be inferred. Matching bounds for different frequency buckets are independent and nonadditive.', '',
            'Density summaries retain precision/recall/microF1,video-macroF1,FP/minute and predicted/reference ratio. Paired group-bootstrap differences compare3s-selected minus1s-selected at a fixed evaluation tolerance;10000resamples/22source groups/seed90. These are descriptive fixed-selection intervals after development exposure,not independent confirmation or multiplicity-adjusted tests.', '',
            'The source supplement contains actual sampled original-frame reviews. Human quiet/heating phases remain meaningful;none of these metrics invalidates dense or sparse human detail. The primary1s85%goal is unchanged. Figure inspection remains pending.', '']
    (output/'README.md').write_bytes(('\n'.join(text)).encode())
    assert all(sha(source/n) == h for n, h in hashes.items()) and all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    names = ['report_motion_tolerance_selection_strata.py', 'frequency_assignment_bounds.py', 'search.py', '../20261019_label_frequency_benchmark/run.py']
    dump(output/'receipt.json', dict(status='numeric_report_complete_plot_review_pending',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_publication_sha256=sha(source/'publication_validation.json'), source_artifact_hashes=hashes,
         source_hashes={n: sha(HERE/n) for n in names}, selected_metric_rows_checked=3328, frequency_per_video_rows=9984,
         density_summary_rows=312, frequency_summary_rows=312, paired_bootstrap_rows=52,
         outputs={x.name: sha(x) for x in output.iterdir() if x.is_file()}, detector_benchmark_run=False, paid_calls=0))
    print(json.dumps(dict(status='numeric_report_complete_plot_review_pending', selected_rows=3328, frequency_rows=9984)), flush=True)


if __name__ == '__main__':main()
