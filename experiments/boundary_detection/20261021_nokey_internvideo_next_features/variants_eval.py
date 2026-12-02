"""Candidates for the pre-pooling InternVideo-Next variants, merged with every existing row.

    Robotable/.venv-gpu python variants_eval.py --features-run 20261022_ivn_variants_v1 \
        --base-run 20261021_ivn_sheets13_all_v1 --run 20261022_ivn_variants_all_v1
    then: computer_vision python run.py spreadsheet --run 20261022_ivn_variants_all_v1 --reps 1000

Vector variants (layer8/12/16/20/24, grid2, grid4, pooled) go through the unchanged Robotable
s1bench method code via all_methods.IvnContext (10 training-free methods, METHODS below); vectors are
L2-normalised, and grid vectors are normalised per region before concatenation (each region weighs
the same). Scalar patch-change scores (pchg12/24 mean/top) use the s1bench score-method rule:
take(times, ranked_peaks(times, score, gap=3), counts). Rows: ivnv_<variant>__<method> and
ivnv_<score>__peaks. Every row of the base run (all unified methods, the earlier InternVideo-Next
rows and the learned heads) is copied verbatim. No labels are read.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import all_methods as A

M = A.M
METHODS = ['egemma_kts_1fps', 'egemma_local_similarity_1fps', 'egemma_window_change_1fps', 'egemma_tree_1fps',
           'ptt_rbf_pelt_budget', 'ptt_l2_pelt_budget', 'ptt_rbf_tree', 'ptt_l2_tree', 'ptt_twfinch', 'ptt_visual_peaks']
VECTORS = ['layer8', 'layer12', 'layer16', 'layer20', 'layer24', 'grid2', 'grid4', 'pooled']
SCORES = ['pchg12_mean', 'pchg12_top', 'pchg24_mean', 'pchg24_top']


def vectors(d, key):
    x = d[key].astype(np.float64)
    if x.ndim == 3:  # regions: normalise each region, then concatenate
        x = x / np.maximum(np.linalg.norm(x, axis=2, keepdims=True), 1e-12)
        x = x.reshape(len(x), -1) / np.sqrt(x.shape[1])
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def main(args):
    src = A.HERE / 'runs' / args.features_run
    base = A.HERE / 'runs' / args.base_run / 'candidates'
    out = A.HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    receipts = json.loads((src / 'receipts.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in A.load_manifest(A.ROOT)}
    errors = []
    for vid in sorted(receipts):
        rec = json.loads((base / f'{vid}.json').read_text(encoding='utf-8'))
        with np.load(A.ROOT / receipts[vid]['path']) as d:
            data = {k: d[k] for k in d.files}
        times = np.arange(len(data['timestamps']), dtype=float)
        for key in VECTORS:
            ctx = A.IvnContext(samples[vid], vectors(data, key), rec['duration_decoded_s'])
            assert ctx.counts == rec['budget_counts']
            for name in METHODS:
                try:
                    res = M.METHODS[name](ctx)
                    rec['methods'][f'ivnv_{key}__{name}'] = {k: [float(t) for t in v] for k, v in res.items()}
                except Exception as exc:
                    errors.append(dict(video=vid, row=f'ivnv_{key}__{name}', error=repr(exc)))
                    print('FAILED', vid, key, name, repr(exc), flush=True)
        for key in SCORES:
            rec['methods'][f'ivnv_{key}__peaks'] = M.take(times, M.ranked_peaks(times, data[key].astype(float), gap=3), rec['budget_counts'])
        rec.setdefault('meta', {})['variants_source'] = receipts[vid]['path']
        (out / 'candidates' / f'{vid}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
        print('done', vid, len(rec['methods']), flush=True)
    (out / 'variants_protocol.json').write_text(json.dumps(dict(features_run=args.features_run, base_run=args.base_run,
                                                                vectors=VECTORS, methods=METHODS, scores=SCORES, errors=errors,
                                                                code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()), indent=1),
                                                encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--features-run', required=True); p.add_argument('--base-run', required=True); p.add_argument('--run', required=True)
    main(p.parse_args())
