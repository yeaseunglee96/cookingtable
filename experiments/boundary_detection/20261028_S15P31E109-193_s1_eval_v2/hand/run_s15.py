"""S15: S11 state stacking with the MediaPipe hand features in the state classifier input.

Error analysis behind it (run_hand.py): hand features lift the per-second "cooking" probe (HGB AUC 0.705 -> 0.754 with
s5+mphand_window4), but appending them to the per-second boundary classifier (S13) did not move boundary kappa.
So use them where they help: the cooking-state model. S15 = methods_v2.s11_state_stack with one change, the state input
  S11  [S5, window4(S5)]                         (unchanged copy in methods_v2.py)
  S15  [S5, hand, window4(S5), window4(hand)]    (hand = run_hand.hand_cols)
The boundary features stay S5 + delta_cols(p) as in S11; same inner 4-fold OOF for p and for the decoder threshold.
S5 and S11 are re-run in the same bench call for a paired comparison.
Also: where the hand detector misses (n_hands == 0 at 1 fps) by R4 cook / non-cook second -> runs/hand_miss.json
Usage: python hand/run_s15.py bench|miss|eval|all  -> runs/s15_R4.json, runs/s15_R0.json, runs/eval_s15.json
"""
import torch  # noqa: F401  first: on this Windows PC torch DLLs fail to load after sklearn/cv2
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_hand as rh  # noqa: E402  registers S13, rebinds bench.hand_cols
from run_hand import HERE, LABELS, PREV, bench, hand_cols, raw_hand  # noqa: E402
from methods_v2 import delta_cols, load_state, state_of, window  # noqa: E402

METHODS = ['S5_hgb_pca_motion', 'S11_state_stack', 'S15_hand_state_stack']


def s15_hand_state_stack():
    hgb = bench.make_model('hgb')

    def m(train, test, ctx):
        E = np.vstack([c['emb'][c['cand']] for c in train])
        pca = bench.PCA(16, random_state=bench.SEED).fit(E)
        base = {c['id']: bench.frame_features(c, pca, motion=True) for c in train + test}
        hand = {c['id']: hand_cols(c) for c in train + test}
        sx = {k: np.column_stack([v, hand[k], window(v), window(hand[k])]) for k, v in base.items()}  # the only change vs S11

        def fit_state(clips):
            X = np.vstack([sx[c['id']][state_of(c) >= 0] for c in clips])
            y = np.concatenate([state_of(c)[state_of(c) >= 0] for c in clips])
            return hgb().fit(X, y)

        origs = sorted({c['original'] for c in train})
        rng = np.random.default_rng(bench.SEED + 7); rng.shuffle(origs)
        inner = {o: i % 4 for i, o in enumerate(origs)}
        p = {}
        for k in range(4):
            mdl = fit_state([c for c in train if inner[c['original']] != k])
            p.update({c['id']: mdl.predict(sx[c['id']]) for c in train if inner[c['original']] == k})
        mdl = fit_state(train)
        p.update({c['id']: mdl.predict(sx[c['id']]) for c in test})
        feats = {k: np.column_stack([base[k], delta_cols(p[k])]) for k in base}

        def fit(clips):
            X = np.vstack([feats[c['id']][c['cand']] for c in clips])
            y = np.concatenate([c['y'][c['cand']] for c in clips])
            return hgb().fit(X, y)

        oof = {}
        for k in range(4):
            mdl2 = fit([c for c in train if inner[c['original']] != k])
            oof.update({c['id']: mdl2.predict(feats[c['id']]) for c in train if inner[c['original']] == k})
        mdl2 = fit(train)
        sc = {c['id']: mdl2.predict(feats[c['id']]) for c in test}
        (thr, dist), f = bench.fit_decoder(train, oof)
        ctx.setdefault('scores', {}).update(sc)
        ctx.setdefault('state_probs', {}).update({c['id']: p[c['id']] for c in test})
        return {c['id']: bench.peaks(sc[c['id']], c['cand'], thr, dist) for c in test}, dict(threshold=thr, min_distance=dist, inner_oof_f1=f)
    return m


bench.METHODS['S15_hand_state_stack'] = s15_hand_state_stack()


def run_bench():
    load_state(LABELS['R4'])  # cooking state is the R4 per-second label for every track (as methods_v2)
    for tr, lab in LABELS.items():
        bench.LABELS = str(lab)
        tag = f's15_{tr}'
        bench.run('primary', METHODS, tag)
        shutil.move(str(PREV / 'runs' / f'{tag}.json'), str(HERE / 'runs' / f'{tag}.json'))


def miss():
    load_state(LABELS['R4'])
    bench.LABELS = str(LABELS['R4'])
    clips = bench.load('primary')
    tab = np.zeros((2, 2), int)  # [cook 0/1][detected 0/1]
    per_clip = []
    for c in clips:
        x, names = raw_hand(c)
        s = state_of(c)
        det = x[:, names.index('n_hands')] > 0
        keep = s >= 0
        for st in (0, 1):
            for d in (0, 1):
                tab[st, d] += int(np.sum(keep & (s == st) & (det == d)))
        per_clip.append(dict(clip=c['id'][:12], source=c['source'], seconds=int(keep.sum()),
                             det_rate=float(det[keep].mean()) if keep.any() else None,
                             cook_share=float(s[keep].mean()) if keep.any() else None))
    rates = sorted(r['det_rate'] for r in per_clip if r['det_rate'] is not None)
    out = dict(target='R4 labeled seconds, primary cohort', human_reviewed=False,
               counts={'noncook_miss': int(tab[0, 0]), 'noncook_det': int(tab[0, 1]), 'cook_miss': int(tab[1, 0]), 'cook_det': int(tab[1, 1])},
               det_rate_cook=float(tab[1, 1] / max(1, tab[1].sum())), det_rate_noncook=float(tab[0, 1] / max(1, tab[0].sum())),
               cook_share_given_miss=float(tab[1, 0] / max(1, tab[:, 0].sum())), cook_share_given_det=float(tab[1, 1] / max(1, tab[:, 1].sum())),
               clips_det_below_10pct=int(sum(r < 0.1 for r in rates)), clips_det_above_60pct=int(sum(r > 0.6 for r in rates)),
               clip_det_rate_quartiles=[float(np.percentile(rates, q)) for q in (25, 50, 75)], per_clip=per_clip)
    (HERE / 'runs/hand_miss.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print({k: v for k, v in out.items() if k != 'per_clip'})


if __name__ == '__main__':
    step = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if step in ('miss', 'all'):
        miss()
    if step in ('bench', 'all'):
        run_bench()
    if step in ('eval', 'all'):
        rh.run_eval([(HERE / f'runs/s15_{tr}.json', m, tr) for tr in LABELS for m in METHODS], 'eval_s15.json')
