"""1s/3s checks of already selected main/restricted policies;never reselect."""
import argparse
import json
from pathlib import Path
import numpy as np
from search import HERE, sha, dump, table
from compare_runs import read_run
from selected_tolerance_diagnostic import greedy_count, graph_count, counts


def main(run):
    folder = HERE/'runs'/run; target = folder/'fixed_tolerance_validation.json'; assert not target.exists()
    assert json.loads((folder/'profile_membership_validation.json').read_text())['status'] == 'passed'
    protocol = json.loads((folder/'protocol.json').read_text()); rows = []; sources = {}
    specs = [('automatic', folder, None)]+[(rule, folder/'family_conditions', rule) for rule in protocol['config']['representations']]
    for name, path, variant in specs:
        _, items, selected, predictions = read_run(path, variant)
        sources[name] = {n: sha(path/n) for n in ['protocol.json', 'crossfit_per_video_scores.csv', 'selected_by_fold.json', 'predictions.jsonl.gz']}
        assert len(selected) == 64
        for row in selected:
            vid = row['video_id']; pred = predictions[row['config_id'], vid]; truth = [b['time_s'] for b in items[vid]['boundaries']]
            previous = -1
            for tolerance in [1, 3]:
                tp = greedy_count(pred, truth, tolerance); assert tp == graph_count(pred, truth, tolerance) and tp >= previous; previous = tp
                metric = counts(tp, len(pred), len(truth))
                if tolerance == 1:
                    assert all(abs(value-float(row[k])) <= 1e-12 for k, value in metric.items())
                rows.append(dict(policy=name+'/'+row['objective'], video_id=vid, config_id=row['config_id'], tolerance_s=tolerance, **metric))
    assert len(rows) == 896
    summary = []
    for policy in sorted({r['policy'] for r in rows}):
        for tolerance in [1, 3]:
            selected = [r for r in rows if r['policy'] == policy and r['tolerance_s'] == tolerance]; assert len(selected) == 32
            summary.append(dict(policy=policy, tolerance_s=tolerance, videos=32,
                f1_macro_video=float(np.mean([r['f1'] for r in selected])),
                **counts(sum(r['tp'] for r in selected), sum(r['n_pred'] for r in selected), sum(r['n_ref'] for r in selected))))
    table(folder/'fixed_tolerance_per_video.csv', rows); dump(folder/'fixed_tolerance_summary.json', summary)
    dump(target, dict(status='passed', per_video_rows_checked=896, original1s_rows_exact=448,
        summary_rows=28, source_hashes=sources, output_hashes={n: sha(folder/n) for n in ['fixed_tolerance_per_video.csv', 'fixed_tolerance_summary.json']},
        generator_sha256=sha(Path(__file__)), helper_sha256=sha(HERE/'selected_tolerance_diagnostic.py'),
        selection_repeated=False, scope='Same saved1s-F1/separate-IoU selected policies at1s/3s. Two maximum matching checks;no new predictions or3s retuning. Primary85pct remains1s.', paid_calls=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('run'); main(parser.parse_args().run)
