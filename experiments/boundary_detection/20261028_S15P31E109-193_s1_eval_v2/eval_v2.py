"""S1 evaluator v2: two purposes + repetition, every number next to a same-count random baseline.

Frozen before comparing new methods (2026-10-28). Reads held-out predictions / scores that bench.py already stored per run,
so every method is scored on exactly the same clips, folds and candidate seconds.

Tracks (reference files from rules.py / Task193):
  A_cook  R4 cook-step boundaries (primary)        A_R3  R3 (Task193 rule, for continuity)
  B_hand  R0 dense hand-action boundaries
Metrics per (method, track):
  f1@tol      1:1 matching within +-0/1/3 s (bench.match), P/R/F1
  random      mean F1 of the same number of random points per clip on the same candidate seconds (REPS draws)
  kappa       chance-corrected F1 = (F1 - F1_random) / (1 - F1_random); 0 = no better than random, 1 = perfect
  budget      recall at a fixed output rate (boundaries per labeled minute) from the method's score, greedy NMS 2 s;
              lets methods with different operating points be compared at the same cost to S2/S3 (NMS 2 s, hand track 1 s)
  segments    label-agnostic segment F1@IoU 0.1/0.25/0.5 (MS-TCN style matching) and over-segmentation ratio
  repetition  A_cook only: recall of recurrence starts (a cook action resuming after it already ran in the clip) and of
              first-occurrence starts, with random baseline
Output: runs/eval_v2.json
"""
import json
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))

from bench import match, prf  # noqa: E402

TOLS = (0, 1, 3)
REPS = 100
SEED = 20261028
TRACKS = {'A_cook': HERE / 'data/context_labels_R4.json', 'A_R3': PREV / 'data/context_labels_R3.json',
          'B_hand': PREV / 'data/context_labels.json'}
BUDGETS = {'A_cook': (2, 4, 6, 8, 12), 'A_R3': (4, 8, 12, 16), 'B_hand': (8, 16, 24, 32)}
# budget NMS: hand-action references are 1 s apart 68% of the time, so a 2 s suppression would cap recall below random there
NMS_DIST = {'A_cook': 2, 'A_R3': 2, 'B_hand': 1}
IOUS = (0.1, 0.25, 0.5)


def read(p):
    return json.loads(Path(p).read_text('utf-8-sig'))


def load_track(path):
    d = read(path)
    bad = {c['original_sha256'] for c in d['clips'] if not c['protocol_compliant']}
    out = {}
    for c in d['clips']:
        if c['original_sha256'] in bad:
            continue
        lab = sorted(c['labeled_samples'])
        ls = set(lab)
        cand = np.array([i for i in lab if i > 0 and i - 1 in ls])
        spans, s = [], None  # contiguous labeled runs [start, end) in seconds
        for i in lab:
            if s is None or i != spans[-1][1]:
                spans.append([i, i + 1]); s = i
            else:
                spans[-1][1] = i + 1
        out[c['clip_sha256']] = dict(refs=[float(i) for i in c['boundary_samples']], cand=cand, spans=spans,
                                     minutes=len(cand) / 60)
    return out


def set_prf(track, preds, tol):
    tp = n = m = 0
    for c, t in track.items():
        p = preds.get(c, [])
        tp += match(p, t['refs'], tol); n += len(p); m += len(t['refs'])
    return prf(tp, n, m)


def random_preds(track, counts, rng):
    return {c: sorted(rng.choice(t['cand'], min(counts[c], len(t['cand'])), replace=False).astype(float).tolist())
            for c, t in track.items()}


def nms_topk(score, cand, k, dist=2):
    s = np.full(len(score), -np.inf)
    s[cand] = np.asarray(score)[cand]
    out, taken = [], np.zeros(len(score), bool)
    for i in np.argsort(-s):
        if len(out) >= k or not np.isfinite(s[i]):
            break
        if taken[max(0, i - dist + 1):i + dist].any():
            continue
        taken[i] = True
        out.append(float(i))
    return sorted(out)


def segments(spans, bounds):
    segs = []
    for a, b in spans:
        cuts = [a] + [int(x) for x in bounds if a < x < b] + [b]
        segs += [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
    return segs


def seg_f1(track, preds, tau):
    tp = fp = n_gt = 0
    for c, t in track.items():
        gt = segments(t['spans'], t['refs'])
        pr = segments(t['spans'], preds.get(c, []))
        used = np.zeros(len(gt), bool)
        n_gt += len(gt)
        for a, b in pr:
            ious = [max(0, min(b, d) - max(a, g)) / (max(b, d) - min(a, g)) for g, d in gt]
            j = int(np.argmax(ious)) if ious else -1
            if j >= 0 and ious[j] >= tau and not used[j]:
                used[j] = True; tp += 1
            else:
                fp += 1
    p = tp / max(1, tp + fp); r = tp / max(1, n_gt)
    return dict(f1=2 * p * r / max(1e-9, p + r), precision=p, recall=r)


def rep_recall(runs, preds, tol, recurrence):
    hit = n = 0
    for c, rr in runs.items():
        p = np.array(preds.get(c, []))
        for r in rr:
            if r['recurrence'] != recurrence or r['start'] == 0:
                continue
            n += 1
            hit += bool(len(p) and np.abs(p - r['start']).min() <= tol)
    return hit / max(1, n), n


def evaluate(track_name, track, preds, scores, rng, runs=None):
    counts = {c: len(preds.get(c, [])) for c in track}
    rnd = [random_preds(track, counts, rng) for _ in range(REPS)]
    res = {'n_pred': sum(counts.values()), 'per_min': sum(counts.values()) / sum(t['minutes'] for t in track.values())}
    for tol in TOLS:
        m = set_prf(track, preds, tol)
        r = float(np.mean([set_prf(track, x, tol)['f1'] for x in rnd]))
        res[f'tol{tol}'] = dict(m, random_f1=r, kappa=(m['f1'] - r) / (1 - r) if r < 1 else 0.0)
    res['segments'] = {}
    for tau in IOUS:
        m = seg_f1(track, preds, tau)
        r = float(np.mean([seg_f1(track, x, tau)['f1'] for x in rnd[:20]]))
        res['segments'][str(tau)] = dict(m, random_f1=r)
    n_gt_seg = sum(len(segments(t['spans'], t['refs'])) for t in track.values())
    res['over_segmentation'] = sum(len(segments(t['spans'], preds.get(c, []))) for c, t in track.items()) / n_gt_seg
    if scores:
        res['budget'] = {}
        for b in BUDGETS[track_name]:
            k = {c: int(round(b * t['minutes'])) for c, t in track.items()}
            bp = {c: nms_topk(scores[c], t['cand'], k[c], NMS_DIST[track_name]) for c, t in track.items() if c in scores}
            rb = [random_preds(track, k, rng) for _ in range(30)]
            res['budget'][str(b)] = {f'tol{tol}': dict(recall=set_prf(track, bp, tol)['recall'],
                                                         precision=set_prf(track, bp, tol)['precision'],
                                                         random_recall=float(np.mean([set_prf(track, x, tol)['recall'] for x in rb])))
                                     for tol in (1, 3)}
            if runs is not None:  # repetition at the same budget: operating-point recall is inflated by output count
                for tol in (1, 3):
                    v, n = rep_recall(runs, bp, tol, True)
                    rv = float(np.mean([rep_recall(runs, x, tol, True)[0] for x in rb]))
                    res['budget'][str(b)][f'recurrence_tol{tol}'] = dict(recall=v, random_recall=rv, n=n)
    if runs is not None:
        res['repetition'] = {}
        for tol in (1, 3):
            for kind, flag in (('recurrence', True), ('first', False)):
                v, n = rep_recall(runs, preds, tol, flag)
                rv = float(np.mean([rep_recall(runs, x, tol, flag)[0] for x in rnd[:30]]))
                res['repetition'][f'{kind}_tol{tol}'] = dict(recall=v, random_recall=rv, n=n)
    return res


# (run file, method, trained on) — every entry is scored on every track
ENTRIES = [
    ('R4_core', 'B0_frozen_native_union', '-'), ('R4_core', 'B1_uniform_grid', 'R4'), ('R4_core', 'U1_step_change', 'R4'),
    ('R4_core', 'U3_pixel_difference', 'R4'), ('R4_core', 'S5_hgb_pca_motion', 'R4'),
    (PREV / 'runs/v13_rule_R3.json', 'S5_hgb_pca_motion', 'R3'),
    (PREV / 'runs/v4_motion.json', 'S5_hgb_pca_motion', 'R0'), (PREV / 'runs/v7_p90.json', 'S5p90_hgb_motion_precision90', 'R0'),
    (PREV / 'runs/v2_all.json', 'B1_uniform_grid', 'R0'), (PREV / 'runs/v2_all.json', 'U1_step_change', 'R0'),
    # new methods (methods_v2.py)
    ('R4_v2', 'S11_state_stack', 'R4'), ('R4_v2', 'S12_tcn', 'R4'), ('R0_v2', 'S11_state_stack', 'R0'), ('R0_v2', 'S12_tcn', 'R0'),
    ('R4_clip', 'S14_clip', 'R4'), ('R0_clip', 'S14_clip', 'R0'),
    # parallel session (hand/): MediaPipe hand features
    (HERE / 'hand/runs/hand_R4.json', 'S13_hgb_motion_mphand', 'R4'), (HERE / 'hand/runs/hand_R0.json', 'S13_hgb_motion_mphand', 'R0'),
    # parallel session (unsup/): KernelCPD, ABD
    *[(HERE / f'unsup/runs/unsup_{r}.json', m, r) for r in ('R4', 'R0') for m in ('K1_kcpd_rbf_emb', 'K2_kcpd_linear_emb', 'A1_abd')],
]


def main(extra=()):
    tracks = {k: load_track(v) for k, v in TRACKS.items()}
    runs = read(HERE / 'data/cook_runs.json')['clips']
    runs = {c: v for c, v in runs.items() if c in tracks['A_cook']}
    out = dict(frozen='2026-10-28', tracks={k: dict(file=str(v.name), refs=sum(len(t['refs']) for t in tracks[k].values()),
                                                    per_min=sum(len(t['refs']) for t in tracks[k].values()) /
                                                    sum(t['minutes'] for t in tracks[k].values())) for k, v in TRACKS.items()},
               human_reviewed=False, results=[])
    for src, method, trained in list(ENTRIES) + list(extra):
        p = Path(src) if isinstance(src, Path) else HERE / 'runs' / f'{src}.json'
        if not p.exists():
            print('missing', p.name); continue
        m = read(p)['methods'][method]
        row = dict(run=p.name, method=method, trained_on=trained, tracks={})
        for k, t in tracks.items():
            # per-entry seed: the random baseline must not depend on the order of ENTRIES
            rng = np.random.default_rng([SEED, zlib.crc32(f'{p.name}|{method}|{k}'.encode())])
            row['tracks'][k] = evaluate(k, t, m['predictions'], m.get('scores') or None, rng, runs if k == 'A_cook' else None)
        out['results'].append(row)
        a, b = row['tracks']['A_cook'], row['tracks']['B_hand']
        print(f"{method[:26]:26s} tr={trained:3s} | A F1@1 {a['tol1']['f1']:.3f} rnd {a['tol1']['random_f1']:.3f} k {a['tol1']['kappa']:.3f}"
              f" rep@3 {a['repetition']['recurrence_tol3']['recall']:.2f}/{a['repetition']['recurrence_tol3']['random_recall']:.2f}"
              f" | B F1@1 {b['tol1']['f1']:.3f} k {b['tol1']['kappa']:.3f} seg@.5 {b['segments']['0.5']['f1']:.3f}", flush=True)
    (HERE / 'runs/eval_v2.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    return out


if __name__ == '__main__':
    main()
