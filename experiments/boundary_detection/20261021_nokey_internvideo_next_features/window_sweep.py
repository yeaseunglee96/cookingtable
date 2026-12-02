"""Window-size sweep for the window-change detector on the 13 spreadsheet videos.

    python window_sweep.py --run 20261022_window_sweep_v1      (computer_vision env)
    python run.py spreadsheet --run 20261022_window_sweep_v1 --reps 1000

Window change (s1bench egemma_window_change_1fps): score(t) = 1 - cos(mean of vectors t-w..t-1,
mean of t..t+w-1), vectors L2-normalised; candidates = s1bench take(ranked_peaks(score, gap=3)).
The original method is w = 3. Here w in WINDOWS with everything else fixed (including the 3 s peak
spacing), on four feature sets: InternVideo-Next 4 s clip mean, InternVideo-Next pooled 768-d,
InternVideo-Next centre (layer 24) and per-frame EmbeddingGemma. w = 3 reproduces the existing
rows exactly (checked). Reference rows (Gemma RBF-PELT, KTS, local similarity, uniform) are copied
from the base run. No labels are read here; all windows are scored on the same labels, so picking
the best window from this table is selection on the evaluation data.
"""
import argparse
import json
from pathlib import Path

import numpy as np

import run as R  # repo s1bench on sys.path via the learned-head run.py

M = R.M
HERE = R.HERE
WINDOWS = [1, 2, 3, 4, 5, 6, 8, 10, 15]
BASE = HERE / 'runs/20261021_ivn_sheets13_all_v1/candidates'
REFS = ['ptt_rbf_pelt_budget', 'egemma_kts_1fps', 'egemma_local_similarity_1fps', 'uniform',
        'egemma_window_change_1fps', 'ivn_clip__egemma_window_change_1fps', 'ivn_centre__egemma_window_change_1fps']


def window_change(x, w):
    x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    score = np.zeros(len(x))
    for i in range(1, len(x)):
        a, b = x[max(0, i - w):i].mean(0), x[i:i + w].mean(0)
        score[i] = 1 - a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-10)
    return score


def main(args):
    out = HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    s13 = json.loads((HERE / 'runs/20261021_ivn_sheets13_v1/receipts.json').read_text(encoding='utf-8'))
    var = json.loads((HERE / 'runs/20261022_ivn_variants_v1/receipts.json').read_text(encoding='utf-8'))
    checks = []
    for vid in sorted(s13):
        base = json.loads((BASE / f'{vid}.json').read_text(encoding='utf-8'))
        rec = dict(video_id=vid, oid=base['oid'], duration_decoded_s=base['duration_decoded_s'], budget_counts=base['budget_counts'],
                   methods={m: base['methods'][m] for m in REFS})
        with np.load(R.ROOT / s13[vid]['path']) as d:
            feats = {'ivnclip': d['clip'].astype(np.float64), 'ivncentre': d['centre'].astype(np.float64)}
        with np.load(R.ROOT / var[vid]['path']) as d:
            feats['ivnpooled'] = d['pooled'].astype(np.float64)
        with np.load(R.H.FEATURES / f'{vid}.{R.H.TAG}.npz') as g:
            feats['gemma'] = g['frames'].astype(np.float64)
        times = np.arange(len(feats['gemma']), dtype=float)
        for name, x in feats.items():
            for w in WINDOWS:
                cands = M.take(times, M.ranked_peaks(times, window_change(x, w), gap=3), base['budget_counts'])
                rec['methods'][f'wc_{name}_w{w}'] = cands
        # w = 3 must equal the existing rows (same code path, independent reimplementation).
        for name, ref in [('gemma', 'egemma_window_change_1fps'), ('ivnclip', 'ivn_clip__egemma_window_change_1fps'),
                          ('ivncentre', 'ivn_centre__egemma_window_change_1fps')]:
            checks.append(all(rec['methods'][f'wc_{name}_w3'][k] == base['methods'][ref][k] for k in base['budget_counts']))
        (out / 'candidates' / f'{vid}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'sweep_protocol.json').write_text(json.dumps(dict(windows=WINDOWS, peak_gap_s=3, features=['ivnclip', 'ivnpooled', 'ivncentre', 'gemma'],
                                                             w3_reproduces_existing_rows=all(checks), n_checks=len(checks),
                                                             code_sha256=R.H.sha(__file__), selection_note='window chosen on evaluation labels'),
                                                        indent=1), encoding='utf-8')
    print('w3 reproduces existing rows:', all(checks), len(checks))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
