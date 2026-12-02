"""S2 confirm-read study with an oracle S3 (S15P31E109-124).

The recommended S2 (adaptive bisection from an 8 s floor plus S1 windows, S15P31E109-95) splits every
neighbouring pair whose readings differ. One misread frame therefore looks like two state changes: S2
spends frames bisecting toward it and S4 reports two false boundaries. The confirm-read rule reads one
extra frame `offset` seconds away whenever a reading disagrees with both neighbours; if that frame agrees
with a neighbour, the odd reading is treated as a misread and is not bisected. Cost = every frame read,
probes included. Data loading, oracle and matching are imported unchanged from S15P31E109-94. No model calls.

Usage (repository root):
    python experiments/frame_sampling/20261021_S15P31E109-124_s2_confirm_read/run.py --run-id 20261021_v1
"""
import argparse, csv, hashlib, importlib.util, json, platform, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
BASE_PATH = ROOT / 'experiments/frame_sampling/20261020_S15P31E109-94_s2_oracle_budget/run.py'
_spec = importlib.util.spec_from_file_location('s2_base', BASE_PATH)
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
TOLS = CFG['tolerances_s']


def burst(p, seed, length_s):
    """Misread whole `length_s` windows with probability p: every frame inside reads the same wrong state."""
    def key(v, t):
        b = int(t // length_s)
        h = int(hashlib.sha256(f'burst|{seed}|{v["id"]}|{b}'.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        return ('misread', b) if h < p else base.seg_index(v, t)
    return key


def adaptive_confirm(v, cands, key, confirm_s=None, floor_s=8, refine_s=1, win_s=2, step_s=1):
    """Recommended adaptive+S1 bisection; with confirm_s, an odd reading is re-checked before it is trusted.
    Returns {time: state} for every frame read."""
    st = {}

    def read(t):
        t = round(t, 3)
        if t not in st:
            st[t] = key(v, t)
        return st[t]

    def confirm(x, left, right):
        """x disagrees with both neighbours: probe nearby, adopt the probe's state if it matches a neighbour."""
        p = x + confirm_s if x + confirm_s < right else x - confirm_s
        if not left < p < right:
            return
        s = read(p)
        if s != st[x] and s in (st[left], st[right]):
            st[x] = s

    seed = base.frange(0, v['dur'], floor_s) + base.windows(v, cands, win_s, step_s)
    pts = sorted(set(round(t, 3) for t in seed if 0 <= t < v['dur']))
    for t in pts:
        read(t)
    if confirm_s:
        for a, x, b in zip(pts, pts[1:], pts[2:]):
            if st[a] == st[b] != st[x]:
                confirm(x, a, b)
    gaps = [(b - a, a, b) for a, b in zip(pts, pts[1:])]
    while gaps:
        gaps.sort(reverse=True)
        width, a, b = gaps.pop(0)
        if width <= refine_s or st[a] == st[b]:
            continue
        m = round((a + b) / 2, 3)
        if m in st:
            continue
        read(m)
        if confirm_s and st[m] not in (st[a], st[b]):
            confirm(m, a, b)
        gaps += [(m - a, a, m), (b - m, m, b)]
    return st


def uniform_reads(v, cands, key, fps):
    return {round(t, 3): key(v, t) for t in base.frange(0, v['dur'], 1 / fps) if t < v['dur']}


def s4(st, smooth):
    times = sorted(st)
    states = [st[t] for t in times]
    if smooth:  # same neighbour smoothing as S15P31E109-94
        states = [states[i - 1] if 0 < i < len(states) - 1 and states[i - 1] == states[i + 1] != states[i] else states[i] for i in range(len(states))]
    return [((a + b) / 2, b - a) for a, b, x, y in zip(times, times[1:], states, states[1:]) if x != y]


def evaluate(videos, cands, reader, key, smooth):
    frames = minutes = ref = pred_n = 0
    hits = {t: 0 for t in TOLS}
    errs, widths = [], []
    for v in videos:
        st = reader(v, cands, key)
        pred = s4(st, smooth)
        p = [x for x, _ in pred]
        frames += len(st); minutes += v['dur'] / 60; ref += len(v['bounds']); pred_n += len(p)
        for t in TOLS:
            k, e = base.match(p, v['bounds'], t)
            hits[t] += k
            if t == max(TOLS):
                errs += e
        widths += [w for _, w in pred]
    row = {'frames_per_min': round(frames / minutes, 2), 'frames_total': frames}
    for t in TOLS:
        row[f'recall@{t}s'] = round(hits[t] / ref, 4)
    row[f'precision@{max(TOLS)}s'] = round(hits[max(TOLS)] / max(1, pred_n), 4)
    row[f'mean_err_s@{max(TOLS)}s'] = round(mean(errs), 3) if errs else None
    row['median_uncertainty_width_s'] = round(median(widths), 3) if widths else None
    return row


REC = 'recommended (adaptive+S1 floor8s →1s)'


def readers():
    rc = CFG['recommended']
    kw = dict(floor_s=rc['floor_s'], refine_s=rc['refine_to_s'], win_s=rc['s1_window_s'], step_s=rc['s1_step_s'])
    out = [(f'uniform {f}fps', lambda v, c, k, f=f: uniform_reads(v, c, k, f)) for f in CFG['uniform_fps']]
    out.append((REC, lambda v, c, k: adaptive_confirm(v, c, k, None, **kw)))
    for off in CFG['confirm_offset_s']:
        out.append((f'recommended + confirm {off}s', lambda v, c, k, off=off: adaptive_confirm(v, c, k, off, **kw)))
    return out


def plot(srows, out):
    sys.path.insert(0, str(ROOT / 'tools/reports'))
    import benchmark_style as bs
    import matplotlib.pyplot as plt
    bs.apply()
    fig, axes = plt.subplots(1, 2, figsize=bs.FIGSIZE['full'])
    series = [(REC, False, '기존 권고', bs.COLORS['baseline'], '--'),
              (REC, True, '기존 권고 + 평활화', bs.COLORS['baseline'], '-'),
              ('recommended + confirm 1s', False, '확인 판독 1초', bs.COLORS['primary'], '--'),
              ('recommended + confirm 1s', True, '확인 판독 1초 + 평활화', bs.COLORS['primary'], '-')]
    rates = CFG['noise']['independent_misread_rates']
    for name, smooth, label, color, ls in series:
        for ax, metric in zip(axes, ('precision@5s', 'frames_per_min')):
            ys = [next(r[metric] for r in srows if r['strategy'] == name and r['noise'] in ('none', 'independent')
                       and r['misread_rate'] == p and r['smoothing'] == smooth) for p in rates]
            ax.plot([p * 100 for p in rates], ys, color=color, linestyle=ls, marker='o', markersize=3, label=label)
    axes[0].set_ylabel('경계 정밀도 (±5초)')
    axes[1].set_ylabel('판독 프레임 수 (분당)')
    for ax in axes:
        ax.set_xlabel('독립 판독 오류율 (%)')
    axes[0].legend(fontsize=6.5, loc='lower left')
    fig.tight_layout()
    bs.save(fig, out / 'confirm_noise')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    args = ap.parse_args()
    out = HERE / 'runs' / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    videos, cands, s1_run = base.load()
    n = CFG['noise']
    rows = []
    for name, reader in readers():
        for smooth in (False, True):
            rows.append({'strategy': name, 'noise': 'none', 'misread_rate': 0.0, 'seed': '', 'smoothing': smooth,
                         **evaluate(videos, cands, reader, base.seg_index, smooth)})
            for kind, rates in (('independent', n['independent_misread_rates'][1:]), ('burst', n['burst_misread_rates'])):
                for p in rates:
                    for seed in n['seeds']:
                        key = base.noisy(p, seed) if kind == 'independent' else burst(p, seed, n['burst_len_s'])
                        rows.append({'strategy': name, 'noise': kind, 'misread_rate': p, 'seed': seed, 'smoothing': smooth,
                                     **evaluate(videos, cands, reader, key, smooth)})
    with (out / 'results.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    groups = {}
    for r in rows:
        groups.setdefault((r['strategy'], r['noise'], r['misread_rate'], r['smoothing']), []).append(r)
    srows = [{'strategy': k[0], 'noise': k[1], 'misread_rate': k[2], 'smoothing': k[3], 'seeds': len(rs),
              **{m: round(mean(x[m] for x in rs), 4) for m in ('frames_per_min', 'recall@1s', 'recall@5s', 'precision@5s')}}
             for k, rs in groups.items()]
    with (out / 'summary.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(srows[0].keys()))
        w.writeheader(); w.writerows(srows)
    plot(srows, out)

    def git(*a):
        return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.strip()
    protocol = {
        'jira': CFG['jira'], 'run_id': args.run_id, 'executed_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'git_head': git('rev-parse', 'HEAD'), 'git_dirty_paths': git('status', '--porcelain', '--', str(HERE.relative_to(ROOT))).splitlines(),
        'code_sha256': base.sha256(__file__), 'config_sha256': base.sha256(HERE / 'config.yaml'),
        'base_code_sha256': base.sha256(BASE_PATH), 'base_config_sha256': base.sha256(BASE_PATH.parent / 'config.yaml'),
        'python': platform.python_version(),
        'inputs': {'dataset_manifest_sha256': base.sha256(ROOT / 'Dataset/manifest.csv'),
                   's1_predictions_sha256': base.sha256(s1_run / 'predictions.jsonl.gz'),
                   's1_selection_sha256': base.sha256(s1_run / 'crossfit_per_video_scores.csv'),
                   'videos': [{'oid': v['oid'], 'label_file': v['label_file'], 'label_sha256': v['label_sha256']} for v in videos]},
        'reference_status': 'user_assumed_gt_human_reviewed_personal (development-exposed 32 videos, not unseen test)',
        'model_calls': 0, 'paid_calls': 0,
        'oracle': 'S3 assumed perfect except simulated misreads (independent per frame, or burst windows); upper bound, not pipeline accuracy',
    }
    (out / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding='utf-8')
    for r in srows:
        print(f"{r['strategy']:<40} {r['noise']:<11} p={r['misread_rate']:<4} sm={int(r['smoothing'])} f/min {r['frames_per_min']:>6} "
              f"R@1 {r['recall@1s']:.3f} R@5 {r['recall@5s']:.3f} P@5 {r['precision@5s']:.3f}")


if __name__ == '__main__':
    main()
