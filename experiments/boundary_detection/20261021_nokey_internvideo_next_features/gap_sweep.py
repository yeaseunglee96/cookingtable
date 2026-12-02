"""Peak-spacing x window grid for the window-change detector on the 13 spreadsheet videos.

    python gap_sweep.py --run 20261022_gap_sweep_v1             (computer_vision env)
    python run.py spreadsheet --run 20261022_gap_sweep_v1 --reps 1000

Window change as in window_sweep.py (score from the mean of w s before vs w s after). Candidates use
the s1bench rule take(ranked_peaks(score, gap)), where gap is the minimum spacing in seconds between
selected peaks (the original method uses gap 3). Grid: GAPS x WINDOWS on the same four feature sets.
Because only local maxima are eligible, a large gap can leave fewer than k candidates; the actual
candidate count is in the scored summary. Everything is scored on the evaluation labels (selection
on evaluation data). Reference rows are copied from the base run. No labels are read here.
"""
import argparse
import json

import numpy as np

import window_sweep as WS

M, R = WS.M, WS.R
GAPS = [1, 2, 3, 4, 5, 6, 8]
WINDOWS = [1, 2, 3, 4, 6]


def main(args):
    out = WS.HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    s13 = json.loads((WS.HERE / 'runs/20261021_ivn_sheets13_v1/receipts.json').read_text(encoding='utf-8'))
    var = json.loads((WS.HERE / 'runs/20261022_ivn_variants_v1/receipts.json').read_text(encoding='utf-8'))
    check = []
    for vid in sorted(s13):
        base = json.loads((WS.BASE / f'{vid}.json').read_text(encoding='utf-8'))
        rec = dict(video_id=vid, oid=base['oid'], duration_decoded_s=base['duration_decoded_s'], budget_counts=base['budget_counts'],
                   methods={m: base['methods'][m] for m in WS.REFS})
        with np.load(R.ROOT / s13[vid]['path']) as d:
            feats = {'ivnclip': d['clip'].astype(np.float64), 'ivncentre': d['centre'].astype(np.float64)}
        with np.load(R.ROOT / var[vid]['path']) as d:
            feats['ivnpooled'] = d['pooled'].astype(np.float64)
        with np.load(R.H.FEATURES / f'{vid}.{R.H.TAG}.npz') as g:
            feats['gemma'] = g['frames'].astype(np.float64)
        times = np.arange(len(feats['gemma']), dtype=float)
        for name, x in feats.items():
            for w in WINDOWS:
                score = WS.window_change(x, w)
                for gap in GAPS:
                    rec['methods'][f'wc_{name}_w{w}_g{gap}'] = M.take(times, M.ranked_peaks(times, score, gap=gap), base['budget_counts'])
        check.append(all(rec['methods']['wc_gemma_w3_g3'][k] == base['methods']['egemma_window_change_1fps'][k] for k in base['budget_counts']))
        (out / 'candidates' / f'{vid}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'sweep_protocol.json').write_text(json.dumps(dict(gaps_s=GAPS, windows_s=WINDOWS, features=['ivnclip', 'ivnpooled', 'ivncentre', 'gemma'],
                                                             w3_g3_reproduces_existing=all(check), code_sha256=R.H.sha(__file__),
                                                             selection_note='parameters chosen on evaluation labels'), indent=1), encoding='utf-8')
    print('w3 g3 reproduces existing:', all(check), len(check))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
