"""S15P31E109-379: cascade validity check from saved candidates only (no extraction, GPU or model calls).

    python -X utf8 research/decisions/20261102_s1_cascade_speedup_plan_analysis/cascade_check.py   (computer_vision env)

Stage 1 = a cheap motion/colour method's saved candidates at 8/min. Stage 2 = the expensive method would only
look within +-r s of those. Per stage-1 method and radius r:
  cover    share of true boundaries within r of any stage-1 candidate (ceiling for stage 2)
  timeline share of video time inside the stage-1 windows (the expensive model's remaining work)
  keep     share of the expensive method's own correct hits (4/min, +-3 s, s1bench one-to-one match) that lie
           within r of a stage-1 candidate, i.e. would survive the cascade if it picked the same points
Writes cascade_check.csv beside this file. Labels, candidates and the matcher come from S15P31E109-301 `common.py`.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BD = ROOT / 'experiments/boundary_detection'
F301 = BD / '20261028_S15P31E109-301_s1_method_families'
IVN_RUNS = BD / '20261021_nokey_internvideo_next_features/runs'
sys.path.insert(0, str(F301))
import common as C  # noqa: E402
import run as RUN  # noqa: E402

CHEAP = ['N02_bgs_window', 'N07_flow_window', 'N09_rotation_window', 'N12_lowlevel_kts', 'N13_lowlevel_window',
         'N14_lowlevel_hmm', 'N20_fusion_new', 'ref_frame_difference_4fps', 'ref_optical_flow_4fps', 'ref_e109_lab_tw5']
CTRL = ['uniform_new']
# expensive methods: s1bench Gemma references, and IVN clip window change at w2 (the B 0.741 row) and w3
GEMMA = ['ref_egemma_kts_1fps', 'ref_egemma_window_change_1fps']
IVN = {'ivn_clip_w2': ('20261022_window_sweep_v1', 'wc_ivnclip_w2'),
       'ivn_clip_w3': ('20261021_ivn_allmethods_v1', 'ivn_clip__egemma_window_change_1fps')}
RADII = (2, 3)
STAGE1_BUDGET, EXPENSIVE_BUDGET, HIT_TOL = '8', '4', 3


def matched(pred, gt, tol):
    """candidate times that the s1bench one-to-one matcher pairs with a label boundary"""
    return [m['candidate_s'] for m in C.match(gt, pred, tol)['matches']]


def near(x, cands, r):
    return len(cands) > 0 and np.min(np.abs(np.asarray(cands) - x)) <= r


def union_len(cands, r, dur):
    """length of the union of [c - r, c + r] clipped to the video"""
    tot, cur = 0.0, None
    for a, b in sorted((max(0, c - r), min(dur, c + r)) for c in cands):
        if cur is None or a > cur[1]:
            tot += cur[1] - cur[0] if cur else 0
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    return tot + (cur[1] - cur[0] if cur else 0)


def ivn_candidates(run, method):
    out = {}
    for p in (IVN_RUNS / run / 'candidates').glob('*.json'):
        j = json.loads(p.read_text(encoding='utf-8'))
        if method in j['methods']:
            out[j['oid'].split(':')[1][:12]] = j['methods'][method]
    return out


def main():
    bench = C.benchmarks()
    cand = RUN.load_candidates('families_v1')
    dur = {k: v['duration_s'] for k, v in C.videos().items()}
    expensive = {e: cand[e] for e in GEMMA}
    expensive.update({e: ivn_candidates(*src) for e, src in IVN.items()})
    rows = []
    for b, items in bench.items():
        # the expensive method's own correct hits, on the videos where it has candidates
        hits = {e: {it['key']: matched(c[it['key']][EXPENSIVE_BUDGET], it['boundaries'], HIT_TOL)
                    for it in items if it['key'] in c} for e, c in expensive.items()}
        for r in RADII:
            for meth in CHEAP + CTRL:
                cov = ng = tl = total = 0
                keep = dict.fromkeys(hits, 0)
                for it in items:
                    if it['key'] not in cand[meth]:
                        continue
                    c, d = cand[meth][it['key']][STAGE1_BUDGET], dur[it['key']]
                    cov += sum(near(g, c, r) for g in it['boundaries'])
                    ng += len(it['boundaries'])
                    tl += union_len(c, r, d)
                    total += d
                    for e in hits:
                        keep[e] += sum(near(h, c, r) for h in hits[e].get(it['key'], []))
                row = dict(bench=b, radius_s=r, stage1=meth, boundaries=ng, cover=round(cov / ng, 4),
                           timeline=round(tl / total, 4))
                for e, h in hits.items():
                    n = sum(len(v) for v in h.values())
                    row[f'{e}_videos'] = len(h)
                    row[f'{e}_hits'] = n
                    row[f'{e}_keep'] = round(keep[e] / n, 4) if n else ''
                rows.append(row)
                print(b, r, f'{meth:28s}', 'cover', row['cover'], 'timeline', row['timeline'],
                      ' '.join(f"{e}={row[f'{e}_keep']}" for e in hits))
    out = HERE / 'cascade_check.csv'
    with out.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('wrote', out.relative_to(ROOT).as_posix())


if __name__ == '__main__':
    main()
