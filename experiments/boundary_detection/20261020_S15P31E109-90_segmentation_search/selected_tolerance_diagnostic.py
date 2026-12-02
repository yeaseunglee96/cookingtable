"""Evaluate frozen selected timestamps at1s/3s;no selection or timestamp changes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import networkx as nx
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from search import HERE, ROOT, sha, dump, table
from compare_runs import read_run


def greedy_count(predictions, references, tolerance):
    pred, truth = sorted(predictions), sorted(references)
    i = j = count = 0
    while i < len(truth) and j < len(pred):
        if pred[j] < truth[i]-tolerance-1e-9: j += 1
        elif truth[i] < pred[j]-tolerance-1e-9: i += 1
        else: count += 1; i += 1; j += 1
    return count


def graph_count(predictions, references, tolerance):
    graph = nx.Graph()
    for i, t in enumerate(references):
        for j, p in enumerate(predictions):
            if abs(p-t) <= tolerance+1e-9: graph.add_edge(('gt', i), ('pred', j))
    return len(nx.max_weight_matching(graph, maxcardinality=True))


def counts(tp, n_pred, n_ref):
    return dict(tp=tp, fp=n_pred-tp, fn=n_ref-tp, n_pred=n_pred, n_ref=n_ref,
        precision=tp/n_pred if n_pred else 0., recall=tp/n_ref if n_ref else 0.,
        f1=2*tp/(n_pred+n_ref) if n_pred+n_ref else 0.)


def main():
    cfgfile = HERE/'config_selected_tolerances.json'; cfg = json.loads(cfgfile.read_text())
    assert cfg['tolerances_s'] == [1, 3] and cfg['paid_calls_allowed'] is False
    out = HERE/'diagnostics/20261020_selected_tolerances_v1'; assert not out.exists(); out.mkdir()
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(), config=cfg,
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in ['selected_tolerance_diagnostic.py', 'config_selected_tolerances.json', 'SELECTED_TOLERANCE_PROTOCOL.md', 'compare_runs.py']},
        scope='Frozen1s-selected F1 and separate-IoU policies;1s/3s evaluation only,no retuning or timestamp/label changes. No new detector benchmark,independent final data,model or paid calls.')
    dump(out/'protocol.json', protocol)
    per_video = []; inputs = {}; cohort = None; n_original = 0
    for spec in cfg['sources']:
        folder = HERE/'runs'/spec['run']; published = HERE/'runs'/spec['run'].split('/')[0]
        assert json.loads((published/'publication_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        p, items, rows, predictions = read_run(folder, spec['variant'])
        signature = {vid: (i['label_sha256'], i['video_sha256'], i['source_group'], i['duration_s'], p['fold_by_video'][vid]) for vid, i in items.items()}
        if cohort is None: cohort = signature
        else: assert signature == cohort
        assert len(items) == 32 and sum(len(i['boundaries']) for i in items.values()) == 419
        assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
        inputs[spec['name']] = dict(source=spec, hashes={n: sha(folder/n) for n in ['protocol.json', 'crossfit_per_video_scores.csv', 'selected_by_fold.json', 'predictions.jsonl.gz']}, publication_sha256=sha(published/'publication_validation.json'))
        assert len(rows) == 64
        for row in rows:
            vid = row['video_id']; item = items[vid]; pred = predictions[row['config_id'], vid]
            truth = [b['time_s'] for b in item['boundaries']]; density = len(truth)/(item['duration_s']/60)
            bucket = 'under_2_per_min' if density < 2 else '2_to_4_per_min' if density < 4 else 'at_least_4_per_min'
            previous = -1
            for tolerance in cfg['tolerances_s']:
                tp = greedy_count(pred, truth, tolerance)
                assert tp == graph_count(pred, truth, tolerance) and tp >= previous; previous = tp
                metric = counts(tp, len(pred), len(truth))
                if tolerance == 1:
                    for k, value in metric.items(): assert abs(value-float(row[k])) <= 1e-12, (spec['name'], vid, k)
                    n_original += 1
                per_video.append(dict(source=spec['name'], objective=row['objective'], video_id=vid,
                    source_group=item['source_group'], density_bucket=bucket, config_id=row['config_id'],
                    tolerance_s=tolerance, duration_s=item['duration_s'], **metric))
    assert len(per_video) == 1152 and n_original == 576
    totals = []
    for spec in cfg['sources']:
        for objective in ['boundary_f1', 'interval_iou']:
            for tolerance in cfg['tolerances_s']:
                for bucket in ['all', 'under_2_per_min', '2_to_4_per_min', 'at_least_4_per_min']:
                    rows = [r for r in per_video if r['source'] == spec['name'] and r['objective'] == objective and r['tolerance_s'] == tolerance and (bucket == 'all' or r['density_bucket'] == bucket)]
                    metric = counts(sum(r['tp'] for r in rows), sum(r['n_pred'] for r in rows), sum(r['n_ref'] for r in rows))
                    totals.append(dict(source=spec['name'], objective=objective, tolerance_s=tolerance, density_bucket=bucket,
                        videos=len(rows), f1_macro_video=float(np.mean([r['f1'] for r in rows])),
                        fp_per_minute=metric['fp']/(sum(r['duration_s'] for r in rows)/60), **metric))
    assert len(totals) == 144
    table(out/'per_video.csv', per_video); table(out/'summary.csv', totals)
    plt.rcParams.update({'svg.fonttype': 'none', 'svg.hashsalt': 'frozen-selected-1s-3s-v1', 'axes.spines.top': False, 'axes.spines.right': False})
    fig, axes = plt.subplots(2, 2, figsize=(11, 8), sharex=True, sharey=True)
    for ax, bucket in zip(axes.flat, ['all', 'under_2_per_min', '2_to_4_per_min', 'at_least_4_per_min']):
        for spec in cfg['sources']:
            if not spec['plot']: continue
            rows = [r for r in totals if r['source'] == spec['name'] and r['objective'] == 'boundary_f1' and r['density_bucket'] == bucket]
            ax.plot([r['tolerance_s'] for r in rows], [r['f1'] for r in rows], marker='o', ms=4, label=spec['name'])
        ax.axhline(.85, color='gray', ls='--', lw=1)
        ax.set(title=bucket, xticks=[1, 3], xlim=(.8, 3.2), ylim=(0, 1), xlabel='Evaluation tolerance +/- seconds', ylabel='One-to-one boundary F1')
    handles, labels = axes[0, 0].get_legend_handles_labels(); fig.legend(handles, labels, loc='lower center', ncol=4, fontsize=8)
    fig.suptitle('Frozen1s-selected policies;only evaluation tolerance changes\nPrimary85% F1 target remains+/-1s;no retuning or GT movement', fontsize=11)
    fig.tight_layout(rect=[0, .11, 1, .92]); fig.savefig(out/'fixed_policy_tolerance.svg', metadata={'Date': None}); fig.savefig(out/'fixed_policy_tolerance.png', dpi=140); plt.close(fig)
    assert all(sha(HERE/n) == h for n, h in protocol['source_hashes'].items())
    for record in inputs.values():
        spec = record['source']; folder = HERE/'runs'/spec['run']
        assert all(sha(folder/n) == h for n, h in record['hashes'].items())
        assert sha(HERE/'runs'/spec['run'].split('/')[0]/'publication_validation.json') == record['publication_sha256']
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    receipt = dict(status='passed', protocol_sha256=sha(out/'protocol.json'), selected_policy_sources=len(cfg['sources']),
        videos_per_source=32, selected_policies=18, per_video_tolerance_rows=1152, aggregate_rows=144,
        original1s_rows_reproduced=576, independent_maximum_matching_rows=1152, inputs=inputs,
        output_hashes={n: sha(out/n) for n in ['per_video.csv', 'summary.csv', 'fixed_policy_tolerance.svg']},
        configuration_selection_repeated=False, labels_changed=False, completed_detector_benchmark=False,
        model_calls=0, paid_calls=0, scope=protocol['scope'])
    dump(out/'validation.json', receipt)
    print(json.dumps({k: v for k, v in receipt.items() if k not in ['inputs', 'output_hashes']}), flush=True)


if __name__ == '__main__': main()
