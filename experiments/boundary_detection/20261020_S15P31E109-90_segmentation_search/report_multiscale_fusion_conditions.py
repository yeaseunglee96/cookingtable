"""Reconcile and explain saved W60 condition metrics, without another search."""
import argparse
import json
import math
from pathlib import Path
from search import HERE, sha, dump, aggregate
from compare_runs import read_run


def main(run):
    source = HERE/'runs'/run;out = source/'family_conditions'
    assert json.loads((source/'multiscale_fusion_prediction_validation.json').read_text())['status'] == 'passed'
    receipt = json.loads((out/'receipt.json').read_text(encoding='utf-8'))
    assert receipt['status'] == 'passed' and receipt['source_prediction_sha256'] == sha(source/'predictions.jsonl.gz')
    summary = json.loads((out/'summary.json').read_text(encoding='utf-8'));assert len(summary) == 210
    lines = ['# Fixed multiscale score-fusion boundary scores: saved condition results', '',
        'Same development-exposed32 videos and unchanged human reference density. Each new fusion/positive/negative condition has63settings;each unfused W59condition has189;old-score regrid has18. Unequal grids are not isolated equal-budget effects. These are saved outer-training-selected restrictions,not independent experiments. Full-search selection is reported separately.', '',
        '| Condition / selection objective | P | R | F1 +/-1s | Same-policy interval IoU | FP/min | Predictions / references |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for variant in sorted(receipt['family_configurations']):
        _, items, rows, _ = read_run(out, variant)
        minutes = sum(r['duration_s'] for r in items.values())/60
        for objective in ['boundary_f1', 'interval_iou']:
            chosen = [r for r in rows if r['objective'] == objective];assert len(chosen) == 32
            computed = aggregate(chosen);saved = next(r for r in summary if r['policy'] == variant+'/'+objective)
            assert all(math.isclose(v, saved[k], rel_tol=1e-10, abs_tol=1e-10) for k, v in computed.items())
            lines.append(f"| {variant}/{objective} | {100*computed['precision']:.2f}% | {100*computed['recall']:.2f}% | {100*computed['f1']:.2f}% | {100*computed['gt_matched_miou_macro_video']:.2f}% | {computed['fp']/minutes:.3f} | {computed['n_pred']}/{computed['n_ref']} |")
    lines += ['', 'Read F1 and IoU from the same row. Temporal descriptor similarity is not verified action semantics. All128W60 fusion panels are independently reduced by scalar arithmetic/order statistics. W59source heldout distances retain full recomputation,training distances retain their original full/sampled scope;this is not a new encoder or distance audit. New policies maximize positive boundary utility with fixed spacing. Same-cohort repeated development exposure and training-case feature reuse limit generalization claims. Fixed3s,density/frequency strata and original-frame failure review remain separate evidence.', '']
    assert not (out/'report.md').exists()
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    dump(out/'report_consistency_validation.json', dict(status='passed', variants=105, summary_rows=210,
        report_sha256=sha(out/'report.md'), summary_sha256=sha(out/'summary.json'), generator_sha256=sha(Path(__file__)),
        reader_sha256=sha(HERE/'compare_runs.py'), scope='Saved condition metrics reconciled;not another detector run or original-frame review.', paid_calls=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
