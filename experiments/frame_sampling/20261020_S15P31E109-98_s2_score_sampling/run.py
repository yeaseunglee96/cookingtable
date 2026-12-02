"""S2 score-driven frame allocation and bisection stop interval with an oracle S3 (S15P31E109-98).

Adds strategies from the S2 methodology survey (S15P31E109-97) to the S15P31E109-94 oracle simulator.
Data loading, oracle S3, S4 and matching are imported from that simulator, so numbers are comparable.

- its: BOLT-style inverse transform sampling on an S1 score (one pass, optional uniform floor).
- ada: AKS-style judge-and-split allocation on an S1 score (one pass).
- stop_interval: the existing adaptive bisection stopped at 1/2/4/8 s. The boundary is placed at the
  midpoint (existing S4) or at the split that minimises within-side feature scatter between the two
  reads (timestamp-supervision rule, Li et al. CVPR 2021). Feature placement uses the 13 videos that
  have committed 2 fps features.

Cost = frames S3 would read. No model calls. Standard library only.

Usage (repository root):
    python experiments/frame_sampling/20261020_S15P31E109-98_s2_score_sampling/run.py --run-id 20261020_v1
"""
import argparse, ast, csv, hashlib, importlib.util, json, math, platform, struct, subprocess, sys, zipfile
from array import array
from datetime import datetime, timezone
from itertools import accumulate
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
BASE_DIR = ROOT / CFG['base_simulator']
_spec = importlib.util.spec_from_file_location('s2_oracle_base', BASE_DIR / 'run.py')
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
TOLS = base.TOLS
STEP = CFG['grid_step_s']
WEEKEND = ROOT / 'experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial'
LF_PATH = ROOT / CFG['score_sources']['lf_rank']['from']


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- inputs --------------------------------------------------------------------------------------
def load_npz(path):
    """Read float32/float64 C-order arrays from an .npz without numpy."""
    assert sys.byteorder == 'little'
    out = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            b = z.read(name)
            assert b[:6] == b'\x93NUMPY', name
            hl, off = (struct.unpack('<H', b[8:10])[0], 10) if b[6] == 1 else (struct.unpack('<I', b[8:12])[0], 12)
            header = ast.literal_eval(b[off:off + hl].decode('latin1'))
            assert not header['fortran_order']
            a = array({'<f4': 'f', '<f8': 'd'}[header['descr']])
            a.frombytes(b[off + hl:])
            shape = header['shape']
            if len(shape) == 1:
                out[name[:-4]] = list(a)
            else:
                n, d = shape
                out[name[:-4]] = [list(a[i * d:(i + 1) * d]) for i in range(n)]
    return out


def grid_n(v):
    return int(math.ceil(v['dur'] / STEP))


def kernel_scores(v, times, weights, sigma):
    n = grid_n(v)
    out = [0.0] * n
    for t, w in zip(times, weights):
        lo, hi = max(0, int((t - 4 * sigma) / STEP)), min(n - 1, int((t + 4 * sigma) / STEP) + 1)
        for i in range(lo, hi + 1):
            out[i] += w * math.exp(-((i * STEP - t) ** 2) / (2 * sigma * sigma))
    return out


def score_sources(videos, cands, sub13):
    src = {}
    sc = CFG['score_sources']
    sig = sc['w35_density']['kernel_sigma_s']
    src['w35_density'] = {v['id']: kernel_scores(v, cands[v['id']], [1.0] * len(cands[v['id']]), sig) for v in videos}
    lf = json.loads(LF_PATH.read_text(encoding='utf-8'))
    key, sig = sc['lf_rank']['budget_key'], sc['lf_rank']['kernel_sigma_s']
    for m in sc['lf_rank']['methods']:
        src[f'lf_{m}'] = {}
        for v in videos:
            ranked = lf[v['id']][m][key]
            k = len(ranked)
            src[f'lf_{m}'][v['id']] = kernel_scores(v, ranked, [(k - r) / k for r in range(k)], sig)
    assert STEP == 0.5, 'signal curves are 2 fps'
    for m in sc['signal']['methods']:
        src[f'sig_{m}'] = {}
        for vid in sub13:
            curve = load_npz(WEEKEND / 'signals' / f'{vid}.npz')[m]
            n = grid_n(next(v for v in videos if v['id'] == vid))
            curve = [x if math.isfinite(x) else 0.0 for x in curve[:n]]
            src[f'sig_{m}'][vid] = curve + [min(curve)] * (n - len(curve))
    return src


def robust(X):
    d = len(X[0])
    cols = list(zip(*X))
    med = [median(c) for c in cols]
    mad = [median(abs(x - med[j]) for x in cols[j]) * 1.4826 or 1.0 for j in range(d)]
    return [[(row[j] - med[j]) / mad[j] for j in range(d)] for row in X]


def unit(X):
    return [[x / (math.sqrt(sum(y * y for y in row)) or 1.0) for x in row] for row in X]


def prefix(X):
    d = len(X[0])
    P, Q = [[0.0] * d], [0.0]
    for row in X:
        P.append([a + b for a, b in zip(P[-1], row)])
        Q.append(Q[-1] + sum(x * x for x in row))
    return P, Q


def load_features(sub13):
    feats = {'lab15': {}, 'full35': {}, 'dino': {}}
    for vid in sub13:
        f = load_npz(WEEKEND / 'features' / f'{vid}.npz')['full_features']
        feats['lab15'][vid] = prefix(robust([row[:15] for row in f]))
        feats['full35'][vid] = prefix(robust(f))
        feats['dino'][vid] = prefix(unit(load_npz(WEEKEND / 'embedding' / f'{vid}.npz')['dino_mean']))
    return feats


# ---- S2 strategies -------------------------------------------------------------------------------
def norm(s):
    lo, hi = min(s), max(s)
    return [(x - lo) / (hi - lo) if hi > lo else 1.0 for x in s]


def its_times(s, k, alpha):
    """Inverse transform sampling: k samples at equal CDF steps of normalised score ** alpha."""
    if k <= 0:
        return []
    r = [x ** alpha for x in norm(s)]
    cdf = list(accumulate(r))
    total = cdf[-1] if cdf and cdf[-1] > 0 else None
    if total is None:
        cdf, total = list(range(1, len(s) + 1)), len(s)
    out, j = [], 0
    for i in range(k):
        target = (i + 0.5) / k * total
        while j < len(cdf) - 1 and cdf[j] < target:
            j += 1
        out.append(j * STEP)
    return out


def its(source, scores, alpha, per_min, floor_s, refine_s=None):
    def pick(v, cands, key):
        budget = max(1, int(round(per_min * v['dur'] / 60)))
        seed = base.frange(0, v['dur'], floor_s) if floor_s else []
        times = seed + its_times(scores[source][v['id']], budget - len(seed), alpha)
        return base.refine(v, times, key, refine_s) if refine_s else times
    return pick


def safety_its(source, scores, alpha, extra_per_min, floor_s, refine_s):
    """Uniform floor + score-proportional extra frames in place of fixed S1 windows, then bisection."""
    def pick(v, cands, key):
        extra = its_times(scores[source][v['id']], int(round(extra_per_min * v['dur'] / 60)), alpha)
        return base.refine(v, base.frange(0, v['dur'], floor_s) + extra, key, refine_s)
    return pick


def ada_times(s, budget, thr, gap):
    z = norm(s)
    n = len(z)
    chosen = []
    max_depth = max(1, math.ceil(math.log2(max(budget, 2))))

    def top(a, b, m):
        order = sorted(range(a, b), key=lambda i: (-z[i], i))
        pick = []
        for i in order:
            if all(abs(i - j) >= gap for j in pick):
                pick.append(i)
            if len(pick) == m:
                return pick
        for i in order:
            if i not in pick:
                pick.append(i)
            if len(pick) == m:
                break
        return pick

    def rec(a, b, m, depth):
        if m <= 0 or b <= a:
            return
        seg = z[a:b]
        if m == 1 or depth >= max_depth or b - a <= 2 * m:
            chosen.extend(top(a, b, m))
            return
        if mean(sorted(seg, reverse=True)[:m]) - mean(seg) >= thr:
            chosen.extend(top(a, b, m))
            return
        mid = (a + b) // 2
        rec(a, mid, m // 2, depth + 1)
        rec(mid, b, m - m // 2, depth + 1)

    mid = n // 2  # AKS starts from two bins
    rec(0, mid, budget // 2, 1)
    rec(mid, n, budget - budget // 2, 1)
    return [i * STEP for i in chosen]


def ada(source, scores, thr, per_min, gap_s):
    def pick(v, cands, key):
        budget = max(1, int(round(per_min * v['dur'] / 60)))
        return ada_times(scores[source][v['id']], budget, thr, max(1, int(round(gap_s / STEP))))
    return pick


# ---- S4 with feature placement -------------------------------------------------------------------
def sse(P, Q, a, b):
    n = b - a
    if n <= 0:
        return 0.0
    return (Q[b] - Q[a]) - sum((pb - pa) ** 2 for pb, pa in zip(P[b], P[a])) / n


def place(a_t, b_t, PQ):
    """Split between two reads at the frame boundary minimising left + right scatter (Li et al. 2021)."""
    P, Q = PQ
    last = len(Q) - 2
    ia, ib = min(last, int(round(a_t / STEP))), min(last, int(round(b_t / STEP)))
    if ib - ia < 2:
        return (a_t + b_t) / 2
    best = min(range(ia + 1, ib + 1), key=lambda j: (sse(P, Q, ia, j) + sse(P, Q, j, ib + 1), j))
    return (best - 0.5) * STEP


def evaluate(videos, cands, picker, key, smooth=False, feat=None):
    """Same metrics as the base simulator; optional feature placement of each S4 boundary."""
    frames = minutes = ref = pred_n = 0
    hits = {t: 0 for t in TOLS}
    errs, widths, per_video = [], [], []
    for v in videos:
        times, pred = base.s4(v, picker(v, cands, key), key, smooth)
        if feat is not None:
            pred = [(place(m - w / 2, m + w / 2, feat[v['id']]), w) for m, w in pred]
        p = [x for x, _ in pred]
        frames += len(times); minutes += v['dur'] / 60; ref += len(v['bounds']); pred_n += len(p)
        for t in TOLS:
            k, e = base.match(p, v['bounds'], t)
            hits[t] += k
            if t == max(TOLS):
                errs += e
                per_video.append({'video': v['id'], 'frames': len(times), 'boundaries': len(v['bounds']), 'hits': k})
        widths += [w for _, w in pred]
    row = {'frames_per_min': round(frames / minutes, 2), 'frames_total': frames}
    for t in TOLS:
        row[f'recall@{t}s'] = round(hits[t] / ref, 4)
    row[f'precision@{max(TOLS)}s'] = round(hits[max(TOLS)] / max(1, pred_n), 4)
    row[f'mean_err_s@{max(TOLS)}s'] = round(mean(errs), 3) if errs else None
    row['median_uncertainty_width_s'] = round(median(widths), 3) if widths else None
    return row, per_video


# ---- main ----------------------------------------------------------------------------------------
def strategies(sources_by_cohort, scores):
    st = CFG['strategies']
    ref = st['reference']
    out = []  # (cohort, strategy name, family, source, params, picker, placement)
    for cohort, srcs in sources_by_cohort.items():
        for f in ref['uniform_fps']:
            out.append((cohort, f'reference uniform {f}fps', 'reference', '', {}, base.uniform(f), 'midpoint'))
        fl = ref['adaptive_s1_floor_s']
        out.append((cohort, f'reference adaptive+S1 floor{fl}s →1s', 'reference', 'w35', {}, base.adaptive(fl, True, 1), 'midpoint'))
        for s in srcs:
            for a in st['its']['alpha']:
                for pm in st['its']['frames_per_min']:
                    for fl_s in st['its']['floor_s']:
                        out.append((cohort, f'its {s} a{a} {pm}f/min floor{fl_s}s', 'its', s,
                                    {'alpha': a, 'frames_per_min_target': pm, 'floor_s': fl_s}, its(s, scores, a, pm, fl_s), 'midpoint'))
            for a in st['its_refine']['alpha']:
                for pm in st['its_refine']['frames_per_min']:
                    for fl_s in st['its_refine']['floor_s']:
                        out.append((cohort, f'its+refine {s} a{a} {pm}f/min floor{fl_s}s →1s', 'its+refine', s,
                                    {'alpha': a, 'frames_per_min_target': pm, 'floor_s': fl_s, 'refine_to_s': 1},
                                    its(s, scores, a, pm, fl_s, st['its_refine']['refine_to_s']), 'midpoint'))
            for thr in st['ada']['threshold']:
                for pm in st['ada']['frames_per_min']:
                    out.append((cohort, f'ada {s} thr{thr} {pm}f/min', 'ada', s, {'threshold': thr, 'frames_per_min_target': pm},
                                ada(s, scores, thr, pm, st['ada']['min_gap_s']), 'midpoint'))
        sn = st.get('safety_net')
        if sn:
            fl, rf = sn['floor_s'], sn['refine_to_s']
            out.append((cohort, f'safety none floor{fl}s →{rf}s', 'safety_net', '', {'floor_s': fl, 'refine_to_s': rf},
                        base.adaptive(fl, False, rf), 'midpoint'))
            for win, step in sn['s1_window']:
                out.append((cohort, f'safety S1 window ±{win}s step{step}s floor{fl}s →{rf}s', 'safety_net', 'w35',
                            {'floor_s': fl, 'refine_to_s': rf}, base.adaptive(fl, True, rf, win, step), 'midpoint'))
            for s in srcs:
                for a in sn['its_alpha']:
                    for e in sn['its_extra_frames_per_min']:
                        out.append((cohort, f'safety its {s} a{a} +{e}f/min floor{fl}s →{rf}s', 'safety_net', s,
                                    {'alpha': a, 'frames_per_min_target': e, 'floor_s': fl, 'refine_to_s': rf},
                                    safety_its(s, scores, a, e, fl, rf), 'midpoint'))
        si = st['stop_interval']
        for r in si['refine_to_s']:
            for placement in si['placement']:
                if placement != 'midpoint' and cohort != 'sub13':
                    continue
                out.append((cohort, f'stop adaptive+S1 floor{si["floor_s"]}s →{r}s {placement}', 'stop_interval', 'w35',
                            {'refine_to_s': r, 'floor_s': si['floor_s']}, base.adaptive(si['floor_s'], True, r), placement))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    args = ap.parse_args()
    out = HERE / 'runs' / args.run_id
    out.mkdir(parents=True, exist_ok=False)

    videos, cands, s1_run = base.load()
    sub13 = sorted(p.stem for p in (WEEKEND / 'signals').glob('*.npz'))
    assert all(any(v['id'] == x for v in videos) for x in sub13)
    cohorts = {'all32': videos, 'sub13': [v for v in videos if v['id'] in sub13]}
    scores = score_sources(videos, cands, sub13)
    feats = load_features(sub13)
    all_src = [k for k in scores if not k.startswith('sig_')]
    sources_by_cohort = {'all32': all_src, 'sub13': all_src + [k for k in scores if k.startswith('sig_')]}

    # the reused evaluator must reproduce the base simulator's published row exactly
    published = next(r for r in csv.DictReader((BASE_DIR / 'runs/20261020_v1/results.csv').open(encoding='utf-8'))
                     if r['strategy'] == 'adaptive+S1 floor8s win±2s →1s' and r['oracle'] == 'segment' and r['misread_rate'] == '0')
    mine, _ = evaluate(videos, cands, base.adaptive(8, True, 1), base.seg_index)
    theirs, _ = base.evaluate(videos, cands, base.adaptive(8, True, 1), base.seg_index)
    reproduction = {'published': {k: published[k] for k in ('frames_per_min', 'recall@1s', 'recall@5s', 'mean_err_s@5s')},
                    'base_evaluate': {k: theirs[k] for k in ('frames_per_min', 'recall@1s', 'recall@5s', 'mean_err_s@5s')},
                    'this_evaluate': {k: mine[k] for k in ('frames_per_min', 'recall@1s', 'recall@5s', 'mean_err_s@5s')}}
    assert mine == theirs, reproduction
    assert all(str(theirs[k]) == published[k] for k in ('frames_per_min', 'recall@5s')), reproduction

    rows, per_video = [], []
    fields = ('alpha', 'frames_per_min_target', 'floor_s', 'threshold', 'refine_to_s')
    for cohort, name, fam, src, params, pick, placement in strategies(sources_by_cohort, scores):
        feat = None if placement == 'midpoint' else feats[placement]
        r, pv = evaluate(cohorts[cohort], cands, pick, base.seg_index, feat=feat)
        rows.append({'cohort': cohort, 'strategy': name, 'family': fam, 'source': src, 'placement': placement,
                     **{f: params.get(f, '') for f in fields}, 'misread_rate': 0, 'seed': '', 'smoothing': False, **r})
        per_video += [{'cohort': cohort, 'strategy': name, **x} for x in pv]
        if len(rows) % 100 == 0:
            print(f'{len(rows)} conditions', flush=True)

    noise = CFG['noise']
    named = {(c, n): (fam, src, params, pick) for c, n, fam, src, params, pick, pl in strategies(sources_by_cohort, scores) if pl == 'midpoint'}
    for name in noise['predeclared_strategies']:
        fam, src, params, pick = named[('all32', name)]
        for seed in noise['seeds']:
            for smooth in (False, True):
                r, _ = evaluate(videos, cands, pick, base.noisy(noise['misread_rate'], seed), smooth)
                rows.append({'cohort': 'all32', 'strategy': name, 'family': fam, 'source': src, 'placement': 'midpoint',
                             **{f: params.get(f, '') for f in fields}, 'misread_rate': noise['misread_rate'], 'seed': seed, 'smoothing': smooth, **r})

    for fname, data in (('results.csv', rows), ('per_video.csv', per_video)):
        with (out / fname).open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
            w.writeheader(); w.writerows(data)

    def git(*a):
        return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.strip()
    protocol = {
        'jira': CFG['jira'], 'run_id': args.run_id, 'executed_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'git_head': git('rev-parse', 'HEAD'), 'git_dirty_paths': git('status', '--porcelain', '--', str(HERE.relative_to(ROOT))).splitlines(),
        'code_sha256': sha256(__file__), 'config_sha256': sha256(HERE / 'config.yaml'),
        'base_simulator': {'path': CFG['base_simulator'], 'run_py_sha256': sha256(BASE_DIR / 'run.py'), 'config_sha256': sha256(BASE_DIR / 'config.yaml')},
        'reproduction_of_base_recommended_row': reproduction,
        'python': platform.python_version(),
        'inputs': {
            'dataset_manifest_sha256': sha256(ROOT / 'Dataset/manifest.csv'),
            's1_w35_predictions_sha256': sha256(s1_run / 'predictions.jsonl.gz'),
            's1_w35_selection_sha256': sha256(s1_run / 'crossfit_per_video_scores.csv'),
            'label_frequency_predictions_sha256': sha256(LF_PATH),
            'weekend_13': {vid: {'signals': sha256(WEEKEND / 'signals' / f'{vid}.npz'), 'features': sha256(WEEKEND / 'features' / f'{vid}.npz'),
                                 'embedding': sha256(WEEKEND / 'embedding' / f'{vid}.npz')} for vid in sub13},
            'videos': [{'oid': v['oid'], 'label_file': v['label_file'], 'label_sha256': v['label_sha256']} for v in videos]},
        'cohorts': {k: [v['id'] for v in c] for k, c in cohorts.items()},
        'reference_status': 'user_assumed_gt_human_reviewed_personal (development-exposed 32 videos, not unseen test)',
        'model_calls': 0, 'paid_calls': 0,
        'oracle': 'S3 assumed perfect (segment identity) unless misread_rate>0; S2 upper bound, not pipeline accuracy',
        'score_caveats': 'w35_density and lf_* are kernel densities of S1 output times (lf weighted by rank), not the detectors\' continuous scores; sig_* are continuous 2 fps scores for 13 videos only',
    }
    (out / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(reproduction, ensure_ascii=False))
    print(f'done: {len(rows)} rows')


if __name__ == '__main__':
    main()
