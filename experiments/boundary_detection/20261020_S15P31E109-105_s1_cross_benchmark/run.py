"""Task105: frozen group-OOF scores versus stored S1 candidates, CPU only."""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import platform
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
S91 = ROOT / 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
REMOTE = 'experiments/boundary_detection/20261020_s1bench_unified/'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def extract_function(source, name):
    """Compile exactly one original function; avoid torch/model imports."""
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = {'np': np}
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<frozen-' + name + '>', 'exec'), namespace)
    return namespace[name]


def center_order(scores):
    centers = np.arange(1, len(scores) - 1)
    peaks = centers[(scores[centers] >= scores[centers - 1]) & (scores[centers] > scores[centers + 1])]
    ranked = lambda ids: sorted(ids, key=lambda i: (-float(scores[i]), int(i)))
    return np.asarray(list(dict.fromkeys(ranked(peaks) + ranked(centers))), dtype=int)


def prf(found, labels, candidates):
    p = found / candidates if candidates else 0.
    r = found / labels if labels else 0.
    return p, r, 2 * p * r / (p + r) if p + r else 0.


def execute(args, out):
    started = time.perf_counter()
    config_bytes = (HERE / 'config.json').read_bytes()
    cfg = json.loads(config_bytes)
    protocol_bytes = (HERE / cfg['contract_path']).read_bytes()
    assert digest(protocol_bytes) == cfg['contract_sha256'], 'Contract changed or not frozen'
    protocol = json.loads(protocol_bytes)
    cohort_path = HERE / protocol['cohort_path']
    cohort_bytes = cohort_path.read_bytes()
    assert digest(cohort_bytes) == cfg['cohort_sha256'], 'Cohort changed'
    videos = json.loads(cohort_bytes)['videos']
    assert len(videos) == 32 and sum(len(v['boundaries']) for v in videos) == 419
    assert protocol['rates_per_minute'] == cfg['rates_per_minute'] == [2, 4, 8]
    assert protocol['tolerances_s'] == cfg['tolerances_s'] == [.5, 1, 3, 5]
    assert protocol['pinned_baseline_commit'] == cfg['baseline_commit']
    assert set(protocol['baseline_methods']) == set(cfg['baseline_methods'])
    assert set(protocol['selectors']) == set(cfg['selectors'])
    assert protocol['cohort_sha256'] == cfg['cohort_sha256']
    snapshot = HERE / 'source_snapshot' / args.run
    snapshot.mkdir(parents=True, exist_ok=False)
    inputs = []

    def preserve(data, name, source):
        destination = snapshot / name
        destination.write_bytes(data)
        inputs.append({'source': source, 'snapshot': destination.relative_to(HERE).as_posix(),
                       'sha256': digest(data), 'bytes': len(data)})
        return data

    def local(path, name):
        return preserve(path.read_bytes(), name, path.relative_to(ROOT).as_posix())

    def remote(path, name):
        return preserve(git('show', cfg['baseline_commit'] + ':' + path), name,
                        'git:' + cfg['baseline_commit'] + ':' + path)

    preserve(Path(__file__).read_bytes(), 'runner.py', 'local-uncommitted-run.py')
    preserve(config_bytes, 'config.json', 'local-config.json')
    preserve(protocol_bytes, 'contract.json', cfg['contract_path'])
    preserve(cohort_bytes, 'cohort.json', protocol['cohort_path'])
    audit_bytes = local(HERE / protocol['input_audit_path'], 'contract_input_audit.json')
    assert digest(audit_bytes) == protocol['input_audit_sha256']
    selector_source = local(S91 / 'train_v2.py', 'train_v2.py')
    selector_hash = digest(selector_source)
    order_frames = extract_function(selector_source, 'order_frames')
    match_source = remote(REMOTE + 's1bench/evaluate.py', 'baseline_evaluate.py')
    match = extract_function(match_source, 'match')
    baseline_summary = list(csv.DictReader(io.StringIO(remote(
        REMOTE + 'runs/20261019_unified/summary_starts.csv', 'baseline_summary.csv').decode('utf-8'))))
    cohort91 = json.loads(local(S91 / 'runs/20261020_cohort_audit_v2/cohort.json', 'cohort91.json'))
    by91 = {v['id']: v for v in cohort91['videos']}
    predictions = {m: {} for m in cfg['baseline_methods']}
    group_audit, ensemble_audit, time_audit = [], [], []
    feature_receipts, times = {}, {}
    primary_protocol_path = S91 / 'runs/20261020_full41_mobile_v2/protocol.json'
    p91 = json.loads(local(primary_protocol_path, 'mobile_protocol.json'))
    assert p91['code_sha256'] == selector_hash
    assert p91['cohort_sha256'] == digest((S91 / 'runs/20261020_cohort_audit_v2/cohort.json').read_bytes())
    for i, entry in enumerate(p91['feature_receipts']):
        payload = local(S91 / entry['path'], f'feature_receipts_{i}.json')
        assert digest(payload) == entry['sha256']
        for vid, receipt in json.loads(payload).items():
            assert vid not in feature_receipts
            feature_receipts[vid] = receipt
    for v in videos:
        vid = v['id']
        csv_bytes = remote(v['csv_path'], 'reference_' + vid + '.csv')
        review_bytes = remote(v['review_path'], 'review_' + vid + '.json')
        assert digest(csv_bytes) == v['csv_sha256'] and digest(review_bytes) == v['review_sha256']
        review = json.loads(review_bytes.decode('utf-8-sig'))
        actual_segments = [s for item in review['videos']
                           if item['sha256'].removeprefix('sha256:') == v['oid'].removeprefix('sha256:')
                           for s in item['annotation']['segments']]
        assert len(actual_segments) == v['segments_count'] and all(s.get('reviewed') is True for s in actual_segments)
        assert by91[vid]['oid'] == v['oid'].removeprefix('sha256:')
        ref = next(r for r in by91[vid]['references'] if r['csv_sha256'] == v['csv_sha256'])
        assert ref['review_sha256'] == v['review_sha256']
        rec = feature_receipts[vid]
        feature_path = ROOT / rec['source']
        assert digest(feature_path.read_bytes()) == rec['sha256']
        assert rec['oid'].removeprefix('sha256:') == v['oid'].removeprefix('sha256:')
        with np.load(feature_path, allow_pickle=False) as data:
            times[vid] = data['times'].copy()
        assert np.allclose(np.diff(times[vid]), .5)
        time_audit.append({'id': vid, 'feature_path': rec['source'], 'feature_sha256': rec['sha256'],
                           'samples': len(times[vid]), 'first_s': float(times[vid][0]), 'last_s': float(times[vid][-1])})
        candidate = json.loads(remote(REMOTE + 'runs/20261019_unified/candidates/' + v['video_id'] + '.json',
                                      'baseline_candidates_' + vid + '.json'))
        assert inputs[-1]['sha256'] == v['baseline_candidate_sha256']
        assert candidate['oid'].removeprefix('sha256:') == v['oid'].removeprefix('sha256:')
        assert candidate['annotation_sha256'] == v['csv_sha256']
        for method in cfg['baseline_methods']:
            predictions[method][vid] = candidate['methods'][method]
    np.savez_compressed(snapshot / 'times.npz', **times)
    inputs.append({'source': 'extracted time grids; original features verified above',
                   'snapshot': (snapshot / 'times.npz').relative_to(HERE).as_posix(),
                   'sha256': digest((snapshot / 'times.npz').read_bytes())})
    for model in cfg['models']:
        run_path = S91 / 'runs' / model['run']
        label, name = model['label'], model['method']
        mp = json.loads(local(run_path / 'protocol.json', label + '_protocol.json'))
        frozen_source = next(s for s in protocol['score_sources'] if s['name'] == label)
        assert inputs[-1]['sha256'] == frozen_source['protocol_sha256']
        assert mp['status'] == 'completed' and mp['code_sha256'] == selector_hash
        assert mp['cohort_sha256'] == p91['cohort_sha256']
        score_bytes = local(run_path / (name + '_oof_scores.npz'), label + '_oof_scores.npz')
        assert digest(score_bytes) == frozen_source['sha256']
        with np.load(io.BytesIO(score_bytes), allow_pickle=False) as data:
            scores = {k: data[k].copy() for k in data.files}
        individual = {vid: [] for vid in scores}
        for fold in range(4):
            for seed in mp['seeds']:
                tag = f'{label}_f{fold}_s{seed}'
                split = run_path / name / f'fold{fold}_seed{seed}'
                receipt = json.loads(local(split / 'receipt.json', tag + '_receipt.json'))
                train, val, test = [set(receipt[k + '_ids']) for k in ['train', 'validation', 'test']]
                groups = [{by91[i]['source_group'] for i in ids} for ids in [train, val, test]]
                assert train.isdisjoint(val | test) and val.isdisjoint(test)
                assert groups[0].isdisjoint(groups[1] | groups[2]) and groups[1].isdisjoint(groups[2])
                assert test == {i for i in scores if mp['folds'][by91[i]['source_group']] == fold}
                assert val == {i for i in scores if mp['folds'][by91[i]['source_group']] == (fold + 1) % 4}
                with np.load(io.BytesIO(local(split / 'test_scores.npz', tag + '_scores.npz')), allow_pickle=False) as data:
                    assert set(data.files) == test
                    for vid in data.files:
                        individual[vid].append(data[vid].copy())
                group_audit.append({'model': label, 'fold': fold, 'seed': seed, 'train_n': len(train),
                                    'validation_n': len(val), 'test_n': len(test), 'group_overlap': 0})
        for vid, arrays in individual.items():
            assert len(arrays) == len(mp['seeds'])
            assert np.array_equal(np.mean(arrays, axis=0), scores[vid])
        ensemble_audit.append({'model': label, 'videos': len(scores), 'seeds': mp['seeds'], 'bitwise_mean_match': True})
        for adapter in cfg['selectors']:
            method = label + '__' + adapter
            predictions[method] = {}
            for v in videos:
                vid = v['id']; values = scores[vid]; ts = times[vid]
                assert len(values) == len(ts) and np.isfinite(values).all()
                order = order_frames(values) if adapter == 'native_observation_times' else center_order(values)
                order = order[(ts[order] > 0) & (ts[order] < v['duration_s'])]
                predictions[method][vid] = {str(rate): sorted(float(ts[i]) for i in order[:round(rate * v['duration_s'] / 60)])
                                            for rate in cfg['rates_per_minute']}
        print('verified OOF:', label, flush=True)
    dump(out / 'input_manifest.json', inputs)
    dump(out / 'oof_audit.json', {'groups': group_audit, 'ensemble': ensemble_audit, 'times': time_audit})
    dump(out / 'candidates.json', predictions)
    rows, detail = [], []
    for method, by_video in predictions.items():
        for rate in cfg['rates_per_minute']:
            for tol in cfg['tolerances_s']:
                batch, errors = [], []
                for v in videos:
                    candidates = by_video[v['id']][str(rate)]
                    assert len(candidates) == len(set(candidates))
                    target = round(rate * v['duration_s'] / 60)
                    if method not in cfg['baseline_methods']:
                        assert len(candidates) <= target and all(0 < t < v['duration_s'] for t in candidates)
                    matched = match(v['boundaries'], candidates, tol)
                    found = matched['found']; nlabels = len(v['boundaries'])
                    p, r, f = prf(found, nlabels, len(candidates))
                    item = dict(method=method, budget_per_min=rate, tolerance_s=tol, video_id=v['video_id'],
                                labels=nlabels, candidates=len(candidates), target_candidates=target, found=found,
                                precision=p, recall=r, f1=f, matched_mae_s=matched['mean_error_s'])
                    detail.append(item); batch.append(item)
                    errors.extend(m['error_s'] for m in matched['matches'])
                found = sum(x['found'] for x in batch); labels = sum(x['labels'] for x in batch)
                nc = sum(x['candidates'] for x in batch); p, r, f = prf(found, labels, nc)
                rows.append(dict(method=method, budget_per_min=rate, tolerance_s=tol, videos=len(batch), labels=labels,
                                 candidates=nc, found=found, precision=p, recall=r, f1=f,
                                 macro_f1=float(np.mean([x['f1'] for x in batch])),
                                 matched_mae_s=float(np.mean(errors)) if errors else None))
        print('evaluated:', method, flush=True)
    write_csv(out / 'summary.csv', rows)
    write_csv(out / 'per_video.csv', detail)
    dump(out / 'summary.json', rows)
    comparison = []
    for current in rows:
        if current['method'] not in cfg['baseline_methods']:
            continue
        old = next(r for r in baseline_summary if r['method'] == current['method'] and
                   float(r['budget_per_min']) == current['budget_per_min'] and float(r['tolerance_s']) == current['tolerance_s'])
        errors = {k: [current[k], old[k]] for k in ['videos', 'labels', 'candidates', 'found'] if current[k] != int(old[k])}
        errors.update({k: [current[k], old[k]] for k in ['precision', 'recall', 'f1', 'macro_f1']
                       if abs(round(current[k], 4) - float(old[k])) > 1e-9})
        if current['matched_mae_s'] is not None and abs(round(current['matched_mae_s'], 3) - float(old['matched_mae_s'])) > 1e-9:
            errors['matched_mae_s'] = [current['matched_mae_s'], old['matched_mae_s']]
        comparison.append(dict(method=current['method'], budget_per_min=current['budget_per_min'],
                               tolerance_s=current['tolerance_s'], differences=errors))
    dump(out / 'baseline_reproduction.json', comparison)
    assert len(comparison) == 60 and not any(r['differences'] for r in comparison), 'Baseline mismatch'
    assert digest((HERE / cfg['contract_path']).read_bytes()) == cfg['contract_sha256']
    assert digest((HERE / 'config.json').read_bytes()) == digest(config_bytes)
    report = ['# S1 CPU cross benchmark', '', 'S15P31E109-105. Local uncommitted execution; frozen development inputs.',
              '', '32 videos / 419 boundaries. Native observation-frame order is primary; center adapter is a separately frozen diagnostic.',
              'Existing scores were optimized for A observation opportunities. These boundary F1 values do not measure action semantics, interval IoU or untouched-test generalization.',
              'No training, GPU inference, API call, model download or original-video decoding was performed.',
              '', '## 4 candidates/minute', '', '| Method | F1 ±1s | F1 ±5s |', '|---|---:|---:|']
    for method in predictions:
        vals = [next(r['f1'] for r in rows if r['method'] == method and r['budget_per_min'] == 4 and r['tolerance_s'] == tol) for tol in [1, 5]]
        report.append(f'| {method} | {vals[0]:.4f} | {vals[1]:.4f} |')
    report += ['', 'All 60 baseline method/budget/tolerance rows reproduce published counts and rounded metrics.',
               'OOF ensemble means were rechecked bitwise against both seed test-score files; source-group train/validation/test overlaps are zero.',
               'CPU evaluation timing excludes previous feature extraction, training and model inference. It is not end-to-end model latency.']
    (out / 'report.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    receipt = dict(jira='S15P31E109-105', status='completed', created_utc=datetime.now(timezone.utc).isoformat(),
                   command=sys.argv, python=sys.version, executable=sys.executable, numpy=np.__version__, platform=platform.platform(),
                   baseline_commit=cfg['baseline_commit'], local_head=git('rev-parse', 'HEAD').decode().strip(),
                   runner_sha256=digest(Path(__file__).read_bytes()), config_sha256=digest(config_bytes),
                   contract_sha256=cfg['contract_sha256'], cohort_sha256=cfg['cohort_sha256'],
                   matcher_source_sha256=digest(match_source), selector_source_sha256=selector_hash,
                   seconds=time.perf_counter() - started, cpu_only=True, api_calls=0, downloads=0, new_training=False,
                   baseline_rows_compared=60, baseline_mismatches=0, methods=len(predictions), summary_rows=len(rows), per_video_rows=len(detail),
                   resource_limitations='No VRAM, GPU inference or end-to-end latency measured; reuses stored development OOF scores.')
    receipt['outputs'] = {p.name: digest(p.read_bytes()) for p in out.iterdir() if p.is_file() and p.name != 'execution_receipt.json'}
    dump(out / 'execution_receipt.json', receipt)
    print(json.dumps(receipt, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    if not args.run.replace('_', '').replace('-', '').isalnum():
        raise ValueError('Run ID must be a simple name')
    out = HERE / 'runs' / args.run
    out.mkdir(parents=True, exist_ok=False)
    try:
        execute(args, out)
    except Exception:
        dump(out / 'failure.json', {'status': 'failed', 'traceback': traceback.format_exc(), 'command': sys.argv})
        raise


if __name__ == '__main__':
    main()
