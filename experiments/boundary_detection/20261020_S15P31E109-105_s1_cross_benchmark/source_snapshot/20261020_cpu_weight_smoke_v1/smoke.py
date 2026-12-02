"""Predeclared CPU inference check on existing group-OOF head checkpoints."""
import ast
import hashlib
import json
import platform
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

B = Path(__file__).resolve().parents[2]
ROOT = B.parents[2]
S91 = ROOT / 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
OUT = B / 'runs/20261020_cpu_weight_smoke_v1'
SNAP = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    started = time.perf_counter()
    spec_bytes = (OUT / 'preflight.json').read_bytes()
    spec = json.loads(spec_bytes)
    assert spec['atol'] == 1e-5 and spec['rtol'] == 0
    assert not (OUT / 'result.json').exists(), 'Existing smoke result must not be overwritten'
    benchmark = B / 'runs' / spec['benchmark_run']
    original_receipt = (benchmark / 'execution_receipt.json').read_bytes()
    assert sha(original_receipt) == spec['benchmark_receipt_sha256']
    receipt = json.loads(original_receipt)
    assert all(sha((benchmark / p).read_bytes()) == h for p, h in receipt['outputs'].items())
    # Load only installed local torch; no model/encoder hub calls.
    import torch
    from torch import nn
    from torch.nn import functional as F
    torch.set_num_threads(spec['threads'])
    source = (S91 / 'train_v2.py').read_bytes()
    assert sha(source) == receipt['selector_source_sha256']
    (SNAP / 'train_v2.py').write_bytes(source)
    tree = ast.parse(source)
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and
             n.name in ['Head', 'feature_inputs', 'order_frames']]
    namespace = {'np': np, 'torch': torch, 'nn': nn, 'F': F}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), '<original-head-and-preprocessing>', 'exec'), namespace)
    Head, features, native = [namespace[n] for n in ['Head', 'feature_inputs', 'order_frames']]
    cohort = json.loads((B / spec['cohort']).read_text(encoding='utf-8'))['videos']
    assert len(cohort) == 32
    run = S91 / 'runs/20261020_full41_mobile_v2'
    protocol_bytes = (run / 'protocol.json').read_bytes()
    protocol = json.loads(protocol_bytes)
    (SNAP / 'protocol.json').write_bytes(protocol_bytes)
    feature_receipts = {}
    for entry in protocol['feature_receipts']:
        raw = (S91 / entry['path']).read_bytes()
        assert sha(raw) == entry['sha256']
        feature_receipts.update(json.loads(raw))
    inputs, xs, times = [], {}, {}
    for video in cohort:
        vid = video['id']; record = feature_receipts[vid]
        file = ROOT / record['source']
        assert sha(file.read_bytes()) == record['sha256']
        with np.load(file, allow_pickle=False) as data:
            xs[vid] = features(data['vector'], data['diff'])[0]['fusion']
            times[vid] = data['times'].copy()
        inputs.append({'id': vid, 'path': record['source'], 'sha256': record['sha256']})
    with np.load(run / 'fusion_tcn_oof_scores.npz', allow_pickle=False) as data:
        original = {v['id']: data[v['id']].copy() for v in cohort}
    ensemble = {v['id']: [] for v in cohort}
    seed_rows, checkpoints = [], []
    load_seconds = inference_seconds = 0.
    for fold in range(4):
        subset = [v for v in cohort if protocol['folds'][v['cohort_source_group']] == fold]
        for seed in protocol['seeds']:
            split = run / 'fusion_tcn' / f'fold{fold}_seed{seed}'
            path = split / 'checkpoint.pt'
            raw = path.read_bytes()
            (SNAP / f'fold{fold}_seed{seed}.pt').write_bytes(raw)
            t0 = time.perf_counter()
            # Trusted locally generated checkpoint contains NumPy normalization arrays.
            checkpoint = torch.load(path, map_location='cpu', weights_only=False)
            mean, std = checkpoint['mean'], checkpoint['std']
            model = Head(len(mean), True).cpu().eval()
            model.load_state_dict(checkpoint['state_dict'], strict=True)
            load_seconds += time.perf_counter() - t0
            checkpoints.append({'fold': fold, 'seed': seed, 'sha256': sha(raw), 'path': path.relative_to(ROOT).as_posix(),
                                'parameters': sum(p.numel() for p in model.parameters()),
                                'device': str(next(model.parameters()).device)})
            with np.load(split / 'test_scores.npz', allow_pickle=False) as saved, torch.inference_mode():
                for v in subset:
                    vid = v['id']
                    x = np.clip((xs[vid] - mean) / std, -10, 10)
                    tensor = torch.from_numpy(x.T.copy()).unsqueeze(0).cpu()
                    t0 = time.perf_counter()
                    output = torch.sigmoid(model(tensor))[0].numpy().copy()
                    inference_seconds += time.perf_counter() - t0
                    difference = float(np.max(np.abs(output - saved[vid])))
                    passed = bool(np.allclose(output, saved[vid], atol=spec['atol'], rtol=spec['rtol']))
                    seed_rows.append({'id': vid, 'fold': fold, 'seed': seed, 'max_absolute_error': difference, 'allclose': passed})
                    ensemble[vid].append(output)
            print('CPU checkpoint inferred:', fold, seed, len(subset), flush=True)
    reconstructed = {vid: np.mean(arrays, axis=0) for vid, arrays in ensemble.items()}
    np.savez_compressed(OUT / 'reconstructed_scores.npz', **reconstructed)
    mean_rows = [{'id': vid, 'max_absolute_error': float(np.max(np.abs(reconstructed[vid] - original[vid]))),
                  'allclose': bool(np.allclose(reconstructed[vid], original[vid], atol=spec['atol'], rtol=spec['rtol']))}
                 for vid in reconstructed]
    saved_candidates = json.loads((benchmark / 'candidates.json').read_text(encoding='utf-8'))
    candidate_rows = []
    for v in cohort:
        vid = v['id']; values = reconstructed[vid]; ts = times[vid]
        centers = np.arange(1, len(values) - 1)
        peaks = centers[(values[centers] >= values[centers - 1]) & (values[centers] > values[centers + 1])]
        rank = lambda a: sorted(a, key=lambda i: (-float(values[i]), int(i)))
        orders = {'native_observation_times': native(values),
                  'center_adapter': np.asarray(list(dict.fromkeys(rank(peaks) + rank(centers))), dtype=int)}
        for selector, order in orders.items():
            order = order[(ts[order] > 0) & (ts[order] < v['duration_s'])]
            for rate in [2, 4, 8]:
                selected = sorted(float(ts[i]) for i in order[:round(rate * v['duration_s'] / 60)])
                old = saved_candidates['mobile_fusion_tcn__' + selector][vid][str(rate)]
                item = {'id': vid, 'selector': selector, 'rate': rate, 'equal': selected == old}
                if not item['equal']:
                    item.update(cpu_candidates=selected, original_candidates=old)
                candidate_rows.append(item)
    dump(OUT / 'score_comparison.json', {'per_seed': seed_rows, 'ensemble': mean_rows})
    dump(OUT / 'candidate_comparison.json', candidate_rows)
    dump(OUT / 'inputs.json', {'features': inputs, 'checkpoints': checkpoints})
    assert (OUT / 'preflight.json').read_bytes() == spec_bytes
    assert (benchmark / 'execution_receipt.json').read_bytes() == original_receipt
    assert all(sha((benchmark / p).read_bytes()) == h for p, h in receipt['outputs'].items())
    status = 'passed' if all(x['allclose'] for x in seed_rows + mean_rows) and all(x['equal'] for x in candidate_rows) else 'failed'
    result = {'jira': 'S15P31E109-105', 'status': status, 'created_utc': datetime.now(timezone.utc).isoformat(),
              'python': sys.version, 'numpy': np.__version__, 'torch': torch.__version__, 'platform': platform.platform(),
              'device': 'cpu', 'threads': spec['threads'], 'videos': 32, 'checkpoint_loads': len(checkpoints),
              'per_seed_score_comparisons': len(seed_rows), 'ensemble_comparisons': len(mean_rows),
              'maximum_absolute_error': max(x['max_absolute_error'] for x in seed_rows + mean_rows),
              'atol': spec['atol'], 'rtol': spec['rtol'], 'candidate_lists': len(candidate_rows),
              'candidate_mismatches': sum(not x['equal'] for x in candidate_rows),
              'checkpoint_load_seconds': load_seconds, 'head_inference_seconds': inference_seconds,
              'total_seconds': time.perf_counter() - started,
              'timing_limit': 'Cached-feature CPU head smoke only; no encoder, video decoding, training or full pipeline latency',
              'code_sha256': sha(Path(__file__).read_bytes()), 'source_head_sha256': sha(source),
              'preflight_sha256': sha(spec_bytes), 'original_benchmark_unchanged': True,
              'training': False, 'downloads': 0, 'api_calls': 0, 'gpu_inference': False,
              'outputs': {p.name: sha(p.read_bytes()) for p in OUT.iterdir() if p.is_file() and p.name != 'result.json'}}
    dump(OUT / 'result.json', result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    assert status == 'passed', 'CPU smoke differs; preserved all comparisons without changing original benchmark'


if __name__ == '__main__':
    try:
        main()
    except Exception:
        dump(OUT / 'failure.json', {'status': 'failed', 'traceback': traceback.format_exc()})
        raise
