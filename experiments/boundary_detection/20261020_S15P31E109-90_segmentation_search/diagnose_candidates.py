"""Retrospective candidate coverage diagnostic, never an executable detector score.

GT is used to audit frozen predictions only. No new model or feature inference.
"""
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from search import HERE, ROOT, dump, table, sha, match


def coverage(times, truth, tolerance):
    times = np.unique(np.asarray(times, float))
    truth = np.asarray(truth, float)
    edges = np.abs(times[:, None] - truth[None, :]) <= tolerance + 1e-9
    count = int(np.sum(maximum_bipartite_matching(csr_matrix(edges), perm_type='column') >= 0)) if edges.size else 0
    independent = len(match(times, truth, tolerance)[0])
    assert count == independent, (count, independent)
    return count


def main():
    source = HERE / 'runs/20261020_wave19_late_fusion_all32'
    out = HERE / 'diagnostics/20261020_candidate_coverage_v2'
    out.mkdir(parents=True, exist_ok=False)
    protocol = json.loads((source / 'protocol.json').read_text(encoding='utf-8'))
    choices = json.loads((source / 'base_choices.json').read_text(encoding='utf-8'))
    selected = json.loads((source / 'selected_evidence.json').read_text(encoding='utf-8'))
    chosen = {(r['video_id'], r['objective']): r['prediction_times_s'] for r in selected}
    wanted = {(r['source_run'], r['source_config_id']) for r in choices}
    predictions = {}
    hashes = {}
    for run in protocol['config']['source_runs']:
        path = HERE / 'runs' / run / 'predictions.jsonl.gz'
        hashes[run] = sha(path)
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                key = (run, row['config_id'])
                if key in wanted:
                    predictions[(key, row['video_id'])] = row['times_s']
    rows, boundary_rows = [], []
    for item in protocol['inputs']:
        vid = item['id']
        fold = protocol['fold_by_video'][vid]
        truth = [r['time_s'] for r in item['boundaries']]
        own = [r for r in choices if r['fold'] == fold]
        pools = {}
        for objective in ['boundary_f1', 'interval_iou']:
            for policy in ['target', 'density_macro_f1']:
                leaves = [r for r in own if r['objective'] == objective and r['base_selection'] == policy]
                pools[f'union_{objective}_{policy}'] = sorted({t for r in leaves for t in predictions[((r['source_run'], r['source_config_id']), vid)]})
            pools['selected_' + objective] = chosen[(vid, objective)]
        pools['union_all_training_choices'] = sorted({t for r in own for t in predictions[((r['source_run'], r['source_config_id']), vid)]})
        density = len(truth) / (item['duration_s'] / 60)
        bucket = 'sparse' if density < 2 else 'medium' if density < 4 else 'dense'
        for name, times in pools.items():
            for tol in [.5, 1, 2, 3]:
                tp = coverage(times, truth, tol)
                rows.append(dict(video_id=vid, source_group=item['source_group'], density_bucket=bucket, pool=name, tolerance_s=tol,
                                 candidates=len(times), references=len(truth), max_match=tp,
                                 actual_unfiltered_f1=2*tp/max(1, len(times)+len(truth)),
                                 oracle_subset_f1_ceiling=2*tp/max(1,tp+len(truth))))
        union = pools['union_all_training_choices']
        for i, t in enumerate(truth):
            nearest = min(union, key=lambda p: (abs(p-t),p)) if union else None
            boundary_rows.append(dict(video_id=vid, boundary_index=i, gt_time_s=t, density_bucket=bucket,
                                      nearest_candidate_s=nearest, nearest_abs_error_s=abs(nearest-t) if nearest is not None else None,
                                      selected_nearest_error_s=min((abs(p-t) for p in pools['selected_boundary_f1']), default=None)))
    table(out / 'per_video.csv', rows)
    table(out / 'per_boundary_nearest.csv', boundary_rows)
    totals = []
    for name in pools:
        for tol in [.5, 1, 2, 3]:
            for bucket in ['all', 'sparse', 'medium', 'dense']:
                group = [r for r in rows if r['pool']==name and r['tolerance_s']==tol and (bucket=='all' or r['density_bucket']==bucket)]
                tp = sum(r['max_match'] for r in group)
                n = sum(r['references'] for r in group)
                pred = sum(r['candidates'] for r in group)
                totals.append(dict(pool=name,tolerance_s=tol,density_bucket=bucket,max_match=tp,references=n,candidates=pred,
                                   maximum_one_to_one_recall=tp/n,actual_unfiltered_f1=2*tp/(pred+n),oracle_subset_f1_ceiling=2*tp/(tp+n)))
    table(out / 'summary.csv', totals)
    dump(out / 'receipt.json',dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),
         code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),code_sha256=sha(Path(__file__)),
         source_protocol_sha256=sha(source/'protocol.json'),source_choices_sha256=sha(source/'base_choices.json'),
         source_selected_evidence_sha256=sha(source/'selected_evidence.json'),prediction_hashes=hashes,
         videos=len(protocol['inputs']),rows_verified=len(rows),paid_calls=0,model_calls=0,
         label_hashes_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in protocol['inputs']),
         limitation='Retrospective oracle coverage only; nearest distances are not one-to-one matches. Not a detector, not held-out final evidence.'))
    report=['# Frozen candidate coverage diagnostic','',
            'GT is used only for retrospective diagnosis. These oracle subset ceilings are NOT benchmark results of a deployable algorithm. Leaves were chosen from each outer training pool. All four training-choice policies are pooled only to measure available candidate coverage. No test labels chose leaf configurations. The cohort remains development-exposed.','',
            'Independent sparse maximum matching agrees with the existing boundary matcher on every row. A one-to-one oracle subset removes every false positive using GT; its precision would be 1 and F1 is 2TP/(TP+Nref). Timestamp adjustment is not allowed. Nearest-candidate rows can reuse the same candidate and must not be read as one-to-one recall.','',
            '| Pool, ±1 s, all videos | Candidates | Matched / GT | Coverage | Unfiltered F1 | Oracle subset F1 ceiling |',
            '|---|---:|---:|---:|---:|---:|']
    for r in totals:
        if r['tolerance_s']==1 and r['density_bucket']=='all':
            report.append(f"| {r['pool']} | {r['candidates']} | {r['max_match']} / {r['references']} | {r['maximum_one_to_one_recall']:.1%} | {r['actual_unfiltered_f1']:.1%} | {r['oracle_subset_f1_ceiling']:.1%} |")
    report += ['', 'Use summary.csv for ±0.5/1/2/3-second and density-specific coverage. Broad candidate unions raise recall by adding proposals; they do not solve selection or demonstrate useful segmentation. All historical GT remains unchanged. Paid calls and new model inference are both zero.']
    (out/'report.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    print('\n'.join(report))


if __name__ == '__main__':
    main()
