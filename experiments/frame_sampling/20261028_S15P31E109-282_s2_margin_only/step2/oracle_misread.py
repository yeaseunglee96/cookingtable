"""S15P31E109-282 step 2 (no model calls). Run from the repository root.
Oracle reads with a misread rate p: each selected frame, with probability p, gets the label of a neighbouring
ground-truth segment (previous or next, at random) instead of its own. 20 seeds per rate. Frame selection, S4
boundary rule and distance-ordered one-to-one matching are the -180 code, unchanged.
"""
import sys, random, csv
from pathlib import Path
E = Path("experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net"); sys.path.insert(0, str(E))
import common as C
from select_frames import select
V = [v for v in C.load_videos() if (E / f"runs/20261027_s2prop/selections/m1_n16_b0/{v['video_id']}.csv").exists()]
MIN = sum(v['n_seconds'] for v in V) / 60
CONDS = ["m2_n8_b0", "m1_n8_b0", "m1_n10_b0", "m1_n16_b0"]
SEL = {(c, v['video_id']): [t for t, _, _, _ in select(v, c)] for c in CONDS for v in V}
SEG = {v['video_id']: C.gt_segments(v) for v in V}
GT = {v['video_id']: sorted(C.gt_boundaries(v['video_id'])) for v in V}
def short(gt):
    return {g for i, g in enumerate(gt) if min(g - (gt[i-1] if i else 0), (gt[i+1] - g) if i + 1 < len(gt) else 1e9) < 4}
def read(segs, t, p, rnd):
    i = next((k for k, (s, e, _) in enumerate(segs) if s <= t < e), len(segs) - 1)
    if rnd.random() < p:
        i = min(max(i + rnd.choice((-1, 1)), 0), len(segs) - 1)
    return C.label_norm(segs[i][2])
out = []
for p in (0.0, 0.1, 0.2):
    for c in CONDS:
        acc = []
        for seed in range(20 if p else 1):
            rnd = random.Random(seed); tp = fp = fn = st = sn = 0
            for v in V:
                vid = v['video_id']; gt = GT[vid]
                pred = [b for b, _, _ in C.boundaries({t: read(SEG[vid], t, p, rnd) for t in SEL[(c, vid)]})]
                h = {r for _, r in C.match(pred, gt, 5)}; tp += len(h); fn += len(gt) - len(h); fp += len(pred) - len(h)
                s = short(gt); sn += len(s); st += len(s & h)
            P, R, F = C.prf(tp, fp, fn); acc.append((P, R, F, st / sn))
        m = [sum(x[i] for x in acc) / len(acc) for i in range(4)]
        fr = sum(len(SEL[(c, v['video_id'])]) for v in V) / MIN
        out.append(dict(misread=p, cond=c, frames_per_min=round(fr, 1), P=round(m[0], 3), R=round(m[1], 3), F1=round(m[2], 3), short_R=round(m[3], 3), seeds=len(acc)))
        print(out[-1])
w = csv.DictWriter(open(Path(__file__).with_name("results.csv"), "w", newline="", encoding="utf-8"), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
