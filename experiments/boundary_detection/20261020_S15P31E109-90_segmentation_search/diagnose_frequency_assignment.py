"""Fixed prediction sensitivity to group assignment among maximum-TP matchings."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
from compare_runs import read_run
from search import HERE, ROOT, sha, dump, table, match
from selected_tolerance_diagnostic import greedy_count
from frequency_assignment_bounds import assignment_bounds


TARGET = HERE/'diagnostics/20261020_frequency_assignment_v1'


def main():
    TARGET.mkdir(exist_ok=False);start = time.perf_counter()
    cfg = json.loads((HERE/'config_frequency_assignment_bounds.json').read_text(encoding='utf-8'))
    assert not cfg['paid_calls_allowed'] and not cfg['new_model_forwards']
    sources = {n: sha(HERE/n) for n in ['diagnose_frequency_assignment.py', 'frequency_assignment_bounds.py',
        'config_frequency_assignment_bounds.json', 'compare_runs.py', 'search.py', 'selected_tolerance_diagnostic.py']}
    dump(TARGET/'protocol.json', dict(execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes=sources, config=cfg, model_calls=0, new_model_forwards=0, paid_calls=0))
    common = None;folds = None;rows = [];witnesses = [];inputs = {};checks = 0
    normalize = lambda s: ' '.join(s.lower().split())
    for source in cfg['sources']:
        folder = HERE/'runs'/source['run'];published = HERE/'runs'/source['publication_run']/'publication_validation.json'
        assert json.loads(published.read_text(encoding='utf-8'))['status'] == 'passed'
        protocol, items, selected, predictions = read_run(folder, source['variant'])
        if common is None:
            common = items;folds = protocol['fold_by_video']
        assert items == common and protocol['fold_by_video'] == folds and len(items) == 32
        assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
        counts = Counter(normalize(s['label']) for i in items.values() for s in i['segments'])
        assert sum(counts.values()) == 451
        inputs[source['name']] = dict(publication_sha256=sha(published), files={n: sha(folder/n) for n in ['protocol.json', 'crossfit_per_video_scores.csv', 'selected_by_fold.json', 'predictions.jsonl.gz']})
        for selected_row in selected:
            vid = selected_row['video_id'];pred = predictions[selected_row['config_id'], vid]
            refs = items[vid]['boundaries'];truth = [r['time_s'] for r in refs]
            buckets = ['singleton' if counts[normalize(r['raw_label'])] == 1 else '2_to_4' if counts[normalize(r['raw_label'])] < 5 else 'at_least_5' for r in refs]
            for tolerance in cfg['tolerances_s']:
                pairs, _ = match(pred, truth, tolerance);nominal = {g for g, _ in pairs}
                maximum = greedy_count(pred, truth, tolerance)
                assert len(pairs) == maximum
                if tolerance == 1:
                    assert maximum == selected_row['tp'] and len(pred) == selected_row['n_pred'] and len(truth) == selected_row['n_ref']
                    checks += 1
                edges = [(p, g) for p, t in enumerate(pred) for g, ref in enumerate(truth) if abs(t-ref) <= tolerance+1e-9]
                for bucket in cfg['frequency_buckets']:
                    targets = {g for g, name in enumerate(buckets) if name == bucket}
                    bound = assignment_bounds(len(pred), len(truth), edges, targets)
                    point = len(nominal & targets)
                    assert bound['tp'] == maximum and bound['minimum_hits'] <= point <= bound['maximum_hits']
                    row = dict(method=source['name'], objective=selected_row['objective'], video_id=vid,
                        tolerance_s=tolerance, bucket=bucket, n_ref=len(targets), nominal_hits=point,
                        minimum_hits=bound['minimum_hits'], maximum_hits=bound['maximum_hits'],
                        width=bound['maximum_hits']-bound['minimum_hits'], overall_tp=maximum)
                    rows.append(row)
                    if row['width']:
                        witnesses.append(dict(**row, prediction_times=pred, reference_times=truth,
                            target_reference_indices=sorted(targets), minimum_witness=bound['minimum_witness'], maximum_witness=bound['maximum_witness']))
    assert len(rows) == 768 and checks == 128
    summary = []
    for method in [s['name'] for s in cfg['sources']]:
        for objective in ['boundary_f1', 'interval_iou']:
            for tolerance in cfg['tolerances_s']:
                for bucket in cfg['frequency_buckets']:
                    subset = [r for r in rows if r['method'] == method and r['objective'] == objective and r['tolerance_s'] == tolerance and r['bucket'] == bucket]
                    assert len(subset) == 32
                    sums = {k: sum(r[k] for r in subset) for k in ['n_ref', 'nominal_hits', 'minimum_hits', 'maximum_hits']}
                    summary.append(dict(method=method, objective=objective, tolerance_s=tolerance, bucket=bucket,
                        **sums, nominal_recall=sums['nominal_hits']/sums['n_ref'], lower_recall=sums['minimum_hits']/sums['n_ref'], upper_recall=sums['maximum_hits']/sums['n_ref']))
    assert len(summary) == 24
    assert all(sha(HERE/n) == h for n, h in sources.items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in common.values())
    for source in cfg['sources']:
        assert all(sha(HERE/'runs'/source['run']/n) == h for n, h in inputs[source['name']]['files'].items())
    table(TARGET/'per_video.csv', rows);table(TARGET/'summary.csv', summary);dump(TARGET/'witnesses.json', witnesses)
    lines = ['# 빈도별 hit의 최대TP 매칭 정책 민감도', '', cfg['scope'], '',
        '기존 예측/정답/설정은 고정했다. 아래 범위는 모든 최대TP 일대일 매칭에서 해당 빈도층 hit를 최소/최대로 하는 범위다. 현재의 특정 거리/동점 규칙 자체가 불확정이라는 뜻이나 통계적 신뢰구간이 아니다. 각 층의 상한은 별도로 구하므로 함께 더해 새TP로 사용할 수 없다. 전체TP/P/R/F1은 바뀌지 않는다.', '',
        '| 방법 / 목표 | 허용초 | 빈도층 | 현재 hit/전체 | 최대TP 매칭 허용범위 |', '|---|---:|---|---:|---:|']
    for r in summary:
        lines.append(f"| {r['method']}/{r['objective']} | {r['tolerance_s']} | {r['bucket']} | {r['nominal_hits']}/{r['n_ref']} | {r['minimum_hits']}~{r['maximum_hits']} |")
    lines += ['', '빈도는 원문 소문자/공백 정규화 문자열 기준이다. 의미 클래스별 precision/F1을 만들지 않으며 GT를 합치거나 수정하지 않는다. 새 분할 방법/성능/완료run이 아니다. 주±1초F185%목표와 기존50완료/최고52.37%를 유지한다.', '']
    (TARGET/'report.md').write_text('\n'.join(lines), encoding='utf-8')
    proof = dict(status='passed', per_video_bucket_rows=768, summary_rows=24, original1s_metric_rows_checked=128,
        ambiguous_bucket_rows=len(witnesses), source_hashes=sources, input_hashes=inputs,
        output_hashes={n: sha(TARGET/n) for n in ['per_video.csv', 'summary.csv', 'witnesses.json', 'report.md']},
        elapsed_seconds=time.perf_counter()-start, selection_repeated=False, new_boundary_predictions=False,
        new_decoded_frames=0, new_model_forwards=0, paid_calls=0,
        scope='Exact integer cardinality/group-hit lexicographic optimization;policy sensitivity bounds,not confidence intervals or alternate F1. No new feature cache or detector run.')
    dump(TARGET/'receipt.json', proof)
    print(json.dumps({k: v for k, v in proof.items() if k not in ['source_hashes', 'input_hashes', 'output_hashes']}), flush=True)


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args();existed = TARGET.exists()
    try:
        main()
    except Exception as error:
        if not existed and TARGET.exists():
            dump(TARGET/'failure.json', dict(status='failed_preserve_partial_diagnostic', exception_type=type(error).__name__, message=str(error)))
        raise
