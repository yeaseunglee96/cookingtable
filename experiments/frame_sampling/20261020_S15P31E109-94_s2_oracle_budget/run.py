"""S2 frame-selection study with an oracle S3 (S15P31E109-94).

For each S2 strategy we pick sample times. The oracle S3 labels every sampled frame with the human
segment it falls in; S4 places a boundary midway between consecutive samples whose state differs and
uses the gap as that boundary's uncertainty width. Scoring against human boundaries therefore measures
what S2's frame choice makes possible, independent of VLM quality. A noise pass then lets the oracle
misread frames to see how each strategy degrades. Cost = frames S3 would read. No model calls.

Usage (repository root):
    python experiments/frame_sampling/20261020_S15P31E109-94_s2_oracle_budget/run.py --run-id 20261020_v1
"""
import argparse, csv, gzip, hashlib, json, math, platform, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
TOLS = CFG['tolerances_s']


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- data ----------------------------------------------------------------------------------------
def load():
    videos = []
    for r in csv.DictReader((ROOT / 'Dataset/manifest.csv').open(encoding='utf-8-sig')):
        segs = [(float(s['start_s']), float(s['end_s']), s['label']) for s in csv.DictReader((ROOT / r['annotation_path']).open(encoding='utf-8-sig'))]
        videos.append({'id': r['video_id'].split('-')[1], 'oid': r['oid'], 'dur': float(r['duration_s']), 'segs': segs,
                       'bounds': [s[0] for s in segs[1:]], 'label_file': r['annotation_path'], 'label_sha256': r['annotation_sha256']})
    run = ROOT / CFG['s1_candidates']['run']
    chosen = {r['video_id']: r['config_id'] for r in csv.DictReader((run / 'crossfit_per_video_scores.csv').open(encoding='utf-8-sig'))
              if r['objective'] == CFG['s1_candidates']['objective']}
    cands = {}
    for line in gzip.open(run / 'predictions.jsonl.gz', 'rt', encoding='utf-8'):
        p = json.loads(line)
        if chosen.get(p['video_id']) == p['config_id']:
            cands[p['video_id']] = sorted(p['times_s'])
    missing = [v['id'] for v in videos if v['id'] not in cands]
    if missing:
        sys.exit(f'missing S1 predictions for {missing}')
    return videos, cands, run


def tokens_per_frame():
    totals = []
    for path in (ROOT / 'video').rglob('*.audit.jsonl'):
        for line in path.open(encoding='utf-8'):
            if '"call_finished"' not in line:
                continue
            usage = (json.loads(line).get('payload') or {}).get('raw_usage') or {}
            if usage.get('totalTokenCount'):
                totals.append(int(usage['totalTokenCount']))
    return (median(totals), len(totals)) if totals else (None, 0)


# ---- oracle S3 and S4 ----------------------------------------------------------------------------
def seg_index(v, t):
    for i, (s, e, _) in enumerate(v['segs']):
        if s <= t < e:
            return i
    return len(v['segs']) - 1


def seg_label(v, t):
    return v['segs'][seg_index(v, t)][2].strip().lower()


def noisy(p, seed):
    """Misread a frame with probability p (deterministic per video, time and seed) as a state that matches nothing."""
    def key(v, t):
        h = int(hashlib.sha256(f'{seed}|{v["id"]}|{t:.3f}'.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        return ('misread', round(t, 3)) if h < p else seg_index(v, t)
    return key


def s4(v, times, key, smooth=False):
    times = sorted(set(round(t, 3) for t in times if 0 <= t < v['dur']))
    states = [key(v, t) for t in times]
    if smooth:  # a single sample that disagrees with identical neighbours is treated as a misread
        states = [states[i - 1] if 0 < i < len(states) - 1 and states[i - 1] == states[i + 1] != states[i] else states[i] for i in range(len(states))]
    return times, [((a + b) / 2, b - a) for a, b, x, y in zip(times, times[1:], states, states[1:]) if x != y]


def match(pred, ref, tol):
    used, errs = set(), []
    for r in ref:
        best = None
        for i, p in enumerate(pred):
            if i not in used and abs(p - r) <= tol and (best is None or abs(p - r) < abs(pred[best] - r)):
                best = i
        if best is not None:
            used.add(best)
            errs.append(abs(pred[best] - r))
    return len(errs), errs


# ---- S2 strategies -------------------------------------------------------------------------------
def frange(a, b, step):
    return [a + i * step for i in range(int(math.floor((b - a) / step + 1e-9)) + 1)]


def windows(v, cands, win_s, step_s):
    out = []
    for c in cands[v['id']]:
        out += frange(max(0, c - win_s), min(v['dur'], c + win_s), step_s)
    return out


def uniform(fps):
    return lambda v, cands, key: frange(0, v['dur'], 1 / fps)


def anchored(floor_s, win_s, step_s):
    """Spec reading: dense around every S1 candidate, sparse floor elsewhere."""
    return lambda v, cands, key: frange(0, v['dur'], floor_s) + windows(v, cands, win_s, step_s)


def refine(v, seed_times, key, step_s, budget=None):
    """Bisect every neighbouring pair whose states differ until the gap is <= step_s.
    With a budget, widest disagreeing gaps are split first and splitting stops when the budget is spent."""
    pts = sorted(set(round(t, 3) for t in seed_times if 0 <= t < v['dur']))
    out = set(pts)
    gaps = [(b - a, a, b) for a, b in zip(pts, pts[1:])]
    while gaps:
        if budget is not None and len(out) >= budget:
            break
        gaps.sort(reverse=True)
        width, a, b = gaps.pop(0)
        if width <= step_s or key(v, a) == key(v, b):
            continue
        m = round((a + b) / 2, 3)
        out.add(m)
        gaps += [(m - a, a, m), (b - m, m, b)]
    return sorted(out)


def adaptive(floor_s, with_s1, refine_s, win_s=2, step_s=1):
    def pick(v, cands, key):
        seed = frange(0, v['dur'], floor_s) + (windows(v, cands, win_s, step_s) if with_s1 else [])
        return refine(v, seed, key, refine_s)
    return pick


def density_floor(dense_s, sparse_s, window_s, min_c, win_s, step_s, refine_s):
    """Floor spacing follows S1 candidate density: dense where >= min_c candidates fall within ±window/2."""
    def pick(v, cands, key):
        c = cands[v['id']]
        seed, t = [], 0.0
        while t < v['dur']:
            seed.append(t)
            busy = sum(1 for x in c if abs(x - t) <= window_s / 2) >= min_c
            t += dense_s if busy else sparse_s
        return refine(v, seed + windows(v, cands, win_s, step_s), key, refine_s)
    return pick


def budget_adaptive(floor_s, per_min, win_s, step_s, refine_s):
    def pick(v, cands, key):
        budget = max(1, int(round(per_min * v['dur'] / 60)))
        return refine(v, frange(0, v['dur'], floor_s) + windows(v, cands, win_s, step_s), key, refine_s, budget)
    return pick


def strategies():
    s = CFG['strategies']
    out = [(f'uniform {f}fps', 'uniform', uniform(f)) for f in s['uniform_fps']]
    for floor_s in s['anchored']['floor_s']:
        for win_s, step_s in s['anchored']['window_step']:
            out.append((f'anchored floor{floor_s}s win±{win_s}s step{step_s}s', 'anchored (spec reading)', anchored(floor_s, win_s, step_s)))
    a = s['adaptive']
    for floor_s in a['floor_s']:
        out.append((f'adaptive floor{floor_s}s →{a["refine_to_s"]}s', 'adaptive', adaptive(floor_s, False, a['refine_to_s'])))
        out.append((f'adaptive+S1 floor{floor_s}s win±{a["s1_window_s"]}s →{a["refine_to_s"]}s', 'adaptive+S1', adaptive(floor_s, True, a['refine_to_s'], a['s1_window_s'], a['s1_step_s'])))
    d = s['density_floor']
    out.append((f'density floor {d["dense_floor_s"]}/{d["sparse_floor_s"]}s +S1 →1s', 'density floor',
                density_floor(d['dense_floor_s'], d['sparse_floor_s'], d['density_window_s'], d['min_candidates'], d['s1_window_s'], d['s1_step_s'], 1)))
    b = s['budget_adaptive']
    for per_min in b['frames_per_min']:
        out.append((f'budget adaptive {per_min}f/min', 'budget adaptive',
                    budget_adaptive(b['floor_s'], per_min, b['s1_window_s'], b['s1_step_s'], b['refine_to_s'])))
    return out


def evaluate(videos, cands, picker, key, smooth=False):
    frames = minutes = ref = pred_n = 0
    hits = {t: 0 for t in TOLS}
    errs, widths, per_video = [], [], []
    for v in videos:
        times, pred = s4(v, picker(v, cands, key), key, smooth)
        p = [x for x, _ in pred]
        frames += len(times); minutes += v['dur'] / 60; ref += len(v['bounds']); pred_n += len(p)
        for t in TOLS:
            k, e = match(p, v['bounds'], t)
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


# ---- figure --------------------------------------------------------------------------------------
def plot(rows, out):
    sys.path.insert(0, str(ROOT / 'tools/reports'))
    import benchmark_style as bs
    import matplotlib.pyplot as plt
    bs.apply()
    fig, ax = plt.subplots(figsize=bs.FIGSIZE['full'])
    families = ['uniform', 'anchored (spec reading)', 'adaptive', 'adaptive+S1', 'density floor', 'budget adaptive']
    colors = dict(zip(families, ['#9aa3a8', '#d9822b', '#3a6ea5', '#08715b', '#8a5a9e', '#24302d']))
    markers = dict(zip(families, ['o', 's', '^', 'D', 'P', 'v']))
    for fam in families:
        pts = sorted((r['frames_per_min'], r['recall@5s']) for r in rows if r['family'] == fam and r['oracle'] == 'segment' and r['misread_rate'] == 0)
        if pts:
            xs, ys = zip(*pts)
            ax.plot(xs, ys, marker=markers[fam], color=colors[fam], label=fam, linewidth=1.4 if fam in ('uniform', 'budget adaptive') else 0)
    ax.set_xscale('log', base=2)
    ax.set_xticks([8, 16, 32, 64, 128], ['8', '16', '32', '64', '128'])
    ax.set_xlabel('판독 프레임 수 (분당, 로그 축)')
    ax.set_ylabel('경계 재현율 (±5초, 오라클 S3)')
    ax.set_ylim(0.7, 1.005)
    ax.legend(loc='lower right', fontsize=7.5)
    bs.save(fig, out / 'cost_recall')


# ---- main ----------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    args = ap.parse_args()
    out = HERE / 'runs' / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    videos, cands, run = load()
    tpf, tpf_n = tokens_per_frame()

    seg_len = sorted(e - s for v in videos for s, e, _ in v['segs'])
    dist = [min((abs(b - c) for c in cands[v['id']]), default=1e9) for v in videos for b in v['bounds']]
    total_min = sum(v['dur'] for v in videos) / 60
    stats = {
        'videos': len(videos), 'segments': len(seg_len), 'boundaries': len(dist), 'minutes': round(total_min, 1),
        'segment_len_s_percentiles': {q: round(seg_len[int(q / 100 * (len(seg_len) - 1))], 2) for q in (10, 25, 50, 75, 90)},
        'segments_shorter_than_s': {t: sum(1 for x in seg_len if x < t) for t in (2, 4, 8, 16)},
        'human_boundaries_per_min': round(len(dist) / total_min, 2),
        's1_candidates_per_min': round(sum(len(c) for c in cands.values()) / total_min, 2),
        'boundary_within_s_of_s1_candidate': {t: round(sum(1 for d in dist if d <= t) / len(dist), 4) for t in (1, 2, 5, 10, 20)},
        'adjacent_same_label_boundaries': sum(1 for v in videos for a, b in zip(v['segs'], v['segs'][1:]) if a[2].strip().lower() == b[2].strip().lower()),
        'tokens_per_frame_median': tpf, 'tokens_per_frame_calls': tpf_n,
    }

    rows, per_video = [], []
    for name, fam, pick in strategies():
        r, pv = evaluate(videos, cands, pick, seg_index)
        rows.append({'strategy': name, 'family': fam, 'oracle': 'segment', 'misread_rate': 0, 'seed': '', 'smoothing': False, **r})
        per_video += [{'strategy': name, **x} for x in pv]
    # label-text oracle: neighbours with identical label text are invisible to a label-only S3
    for name, fam, pick in strategies():
        if name in ('uniform 1fps', 'anchored floor16s win±4s step1s', 'adaptive+S1 floor8s win±2s →1s', 'density floor 4/16s +S1 →1s'):
            r, _ = evaluate(videos, cands, pick, seg_label)
            rows.append({'strategy': name, 'family': fam, 'oracle': 'label_text', 'misread_rate': 0, 'seed': '', 'smoothing': False, **r})
    # misread noise
    noise_set = ('uniform 0.5fps', 'uniform 1fps', 'anchored floor8s win±4s step1s', 'adaptive+S1 floor8s win±2s →1s', 'density floor 4/16s +S1 →1s', 'budget adaptive 25f/min')
    for p in CFG['noise']['misread_rates'][1:]:
        for seed in CFG['noise']['seeds']:
            key = noisy(p, seed)
            for name, fam, pick in strategies():
                if name not in noise_set:
                    continue
                for smooth in (False, True):
                    r, _ = evaluate(videos, cands, pick, key, smooth)
                    rows.append({'strategy': name, 'family': fam, 'oracle': 'segment', 'misread_rate': p, 'seed': seed, 'smoothing': smooth, **r})

    with (out / 'results.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    with (out / 'per_video.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(per_video[0].keys()))
        w.writeheader(); w.writerows(per_video)
    (out / 'stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')
    plot(rows, out)

    def git(*a):
        return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.strip()
    protocol = {
        'jira': CFG['jira'], 'run_id': args.run_id, 'executed_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'git_head': git('rev-parse', 'HEAD'), 'git_dirty_paths': git('status', '--porcelain', '--', str(HERE.relative_to(ROOT))).splitlines(),
        'code_sha256': sha256(__file__), 'config_sha256': sha256(HERE / 'config.yaml'),
        'python': platform.python_version(),
        'inputs': {'dataset_manifest_sha256': sha256(ROOT / 'Dataset/manifest.csv'),
                   's1_predictions_sha256': sha256(run / 'predictions.jsonl.gz'),
                   's1_selection_sha256': sha256(run / 'crossfit_per_video_scores.csv'),
                   'videos': [{'oid': v['oid'], 'label_file': v['label_file'], 'label_sha256': v['label_sha256']} for v in videos]},
        'reference_status': 'user_assumed_gt_human_reviewed_personal (development-exposed 32 videos, not unseen test)',
        'model_calls': 0, 'paid_calls': 0,
        'oracle': 'S3 assumed perfect (segment identity) unless oracle=label_text or misread_rate>0; this is an upper bound for S2, not pipeline accuracy',
    }
    (out / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding='utf-8')

    for r in rows:
        if r['misread_rate'] == 0 or (r['seed'] == 0):
            print(f"{r['strategy']:<44} {r['oracle']:<10} p={r['misread_rate']:<4} sm={int(r['smoothing'])} f/min {r['frames_per_min']:>6}  "
                  f"R@1 {r['recall@1s']:.3f} R@5 {r['recall@5s']:.3f} P@5 {r['precision@5s']:.3f} err {r['mean_err_s@5s']}")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == '__main__':
    main()
