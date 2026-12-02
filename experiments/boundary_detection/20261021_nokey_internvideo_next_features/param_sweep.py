"""KTS and PELT parameter sweep on InternVideo-Next 4 s clip vectors (13 spreadsheet videos).

    python param_sweep.py --run 20261022_param_sweep_v1         (computer_vision env)
    python run.py spreadsheet --run 20261022_param_sweep_v1 --reps 1000

KTS: s1bench kts_boundaries algorithm (same dynamic programme) with a choice of gram matrix -
linear (x x^T, the s1bench default) or RBF exp(-g * d^2 / median d^2) with g in {0.5, 1, 2} - and
minimum segment length 1-6 s. PELT: the kit's exact solver with the s1bench per-budget penalty
search (ptt.pelt_budget), cost L2 (ptt.l2_costs) or RBF (ptt.rbf_costs, gamma factor g), minimum
segment length 1/2/3/4/6 s. Vectors L2-normalised. Window-change rows (w 1-6 s, peak gap 3 s) are
added for comparison. Defaults reproduce existing rows (checked): KTS linear min 3 = ivn_clip
KTS, PELT RBF g 0.5 min 2 = ivn_clip RBF-PELT, PELT L2 min 2 = ivn_clip L2-PELT. All settings are
scored on the evaluation labels (selection on evaluation data). No labels are read here.
"""
import argparse
import json

import numpy as np

import window_sweep as WS

M, R = WS.M, WS.R
P = R.P
KTS_KERNELS = ['linear', 'rbf0.5', 'rbf1', 'rbf2']
KTS_MIN = [1, 2, 3, 4, 5, 6]
PELT_COSTS = ['l2', 'rbf0.25', 'rbf0.5', 'rbf1', 'rbf2']
PELT_MIN = [1, 2, 3, 4, 6]
WC_W = [1, 2, 3, 4, 6]


def rbf_gram(x, g):
    d2 = np.maximum(0., 2 - 2 * (x @ x.T))
    up = d2[np.triu_indices(len(x), 1)]
    med = float(np.median(up[up > 1e-12])) if np.any(up > 1e-12) else 1.
    return np.exp(-g / med * d2)


def kts_gram(gram, k, min_len):
    """methods.kts_boundaries with the gram matrix passed in (identical DP)."""
    n = len(gram)
    if k <= 0:
        return []
    k = min(k, n // min_len - 1)
    prefix = np.zeros((n + 1, n + 1), np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    cohesion = np.zeros((n + 1, n + 1), np.float64)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        cohesion[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int32)
    dp[0, 0] = 0.
    for segment in range(1, k + 2):
        for j in range(segment * min_len, n + 1):
            ii = np.arange((segment - 1) * min_len, j - min_len + 1)
            values = dp[segment - 1, ii] + cohesion[ii, j]
            best = int(np.argmax(values))
            dp[segment, j] = values[best]
            back[segment, j] = ii[best]
    j, result = n, []
    for segment in range(k + 1, 0, -1):
        j = int(back[segment, j])
        if j > 0:
            result.append(float(j))
    return sorted(result)


def main(args):
    out = WS.HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    s13 = json.loads((WS.HERE / 'runs/20261021_ivn_sheets13_v1/receipts.json').read_text(encoding='utf-8'))
    checks = []
    for vid in sorted(s13):
        base = json.loads((WS.BASE / f'{vid}.json').read_text(encoding='utf-8'))
        counts = base['budget_counts']
        rec = dict(video_id=vid, oid=base['oid'], duration_decoded_s=base['duration_decoded_s'], budget_counts=counts,
                   methods={m: base['methods'][m] for m in WS.REFS + ['ivn_clip__egemma_kts_1fps', 'ivn_clip__ptt_rbf_pelt_budget', 'ivn_clip__ptt_l2_pelt_budget']})
        with np.load(R.ROOT / s13[vid]['path']) as d:
            x = d['clip'].astype(np.float64)
        x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        times = np.arange(len(x), dtype=float)
        grams = {'linear': x @ x.T, **{f'rbf{g}': rbf_gram(x, g) for g in [0.5, 1, 2]}}
        for kern in KTS_KERNELS:
            for mn in KTS_MIN:
                rec['methods'][f'kts_{kern}_min{mn}'] = {key: kts_gram(grams[kern], k, mn) for key, k in counts.items()}
        costs = {'l2': P.l2_costs(x), **{f'rbf{g}': P.rbf_costs(x, g) for g in [0.25, 0.5, 1, 2]}}
        for c in PELT_COSTS:
            for mn in PELT_MIN:
                rec['methods'][f'pelt_{c}_min{mn}'] = {key: sorted(float(t) for t in P.pelt_budget(costs[c], mn, k)[0]) for key, k in counts.items()}
        for w in WC_W:
            rec['methods'][f'wc_w{w}_g3'] = M.take(times, M.ranked_peaks(times, WS.window_change(x, w), gap=3), counts)
        m = rec['methods']
        checks.append(all(m['kts_linear_min3'][k] == m['ivn_clip__egemma_kts_1fps'][k] and m['pelt_rbf0.5_min2'][k] == m['ivn_clip__ptt_rbf_pelt_budget'][k]
                          and m['pelt_l2_min2'][k] == m['ivn_clip__ptt_l2_pelt_budget'][k] and m['wc_w3_g3'][k] == m['ivn_clip__egemma_window_change_1fps'][k]
                          for k in counts))
        (out / 'candidates' / f'{vid}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
        print('done', vid, flush=True)
    (out / 'sweep_protocol.json').write_text(json.dumps(dict(kts_kernels=KTS_KERNELS, kts_min=KTS_MIN, pelt_costs=PELT_COSTS, pelt_min=PELT_MIN, wc_windows=WC_W,
                                                             features='InternVideo-Next 4 s clip mean (L2-normalised)', defaults_reproduce_existing=all(checks),
                                                             code_sha256=R.H.sha(__file__), selection_note='parameters chosen on evaluation labels'),
                                                        indent=1), encoding='utf-8')
    print('defaults reproduce existing rows:', all(checks), len(checks))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
