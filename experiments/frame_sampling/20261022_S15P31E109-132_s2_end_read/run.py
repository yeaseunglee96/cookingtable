"""S2 end-of-video read with an oracle S3 (S15P31E109-132).

The recommended S2 seeds its first reads every 8 s from 0 s plus S1 windows. When the video length is not a
multiple of 8 s, the stretch after the last grid read is never seen, and a short final step there (e.g. "add
cheese -> finish") is missed by every variant (S15P31E109-127: 5 of 6 misses). This adds one first-round read
`end_offset` seconds before the end and lets the usual bisection refine from it. Everything else, including
the confirm-read rule and the noise models, is imported unchanged from S15P31E109-124. No model calls.

Usage (repository root):
    python experiments/frame_sampling/20261022_S15P31E109-132_s2_end_read/run.py --run-id 20261022_v1
"""
import argparse, csv, importlib.util, json, platform, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CFG = json.loads((HERE / 'config.yaml').read_text(encoding='utf-8'))
PREV_PATH = ROOT / 'experiments/frame_sampling/20261021_S15P31E109-124_s2_confirm_read/run.py'
_spec = importlib.util.spec_from_file_location('s2_confirm', PREV_PATH)
prev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prev)
base = prev.base
sys.path.insert(0, str(ROOT / 'tools/reports'))
import benchmark_style as bs  # noqa: E402


def adaptive(v, cands, key, confirm_s=None, end_s=None, floor_s=8, refine_s=1, win_s=2, step_s=1):
    """S15P31E109-124 adaptive_confirm with an optional extra first-round read end_s seconds before the end."""
    st = {}

    def read(t):
        t = round(t, 3)
        if t not in st:
            st[t] = key(v, t)
        return st[t]

    def confirm(x, left, right):
        p = x + confirm_s if x + confirm_s < right else x - confirm_s
        if not left < p < right:
            return
        s = read(p)
        if s != st[x] and s in (st[left], st[right]):
            st[x] = s

    seed = base.frange(0, v['dur'], floor_s) + base.windows(v, cands, win_s, step_s)
    if end_s is not None:
        seed.append(max(0.0, v['dur'] - end_s))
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


def readers():
    rc, end, cf = CFG['recommended'], CFG['end_offset_s'], CFG['confirm_offset_s']
    kw = dict(floor_s=rc['floor_s'], refine_s=rc['refine_to_s'], win_s=rc['s1_window_s'], step_s=rc['s1_step_s'])
    return [
        ('기존 권고', lambda v, c, k: adaptive(v, c, k, None, None, **kw)),
        ('기존 권고 + 끝 판독', lambda v, c, k: adaptive(v, c, k, None, end, **kw)),
        ('확인 1초', lambda v, c, k: adaptive(v, c, k, cf, None, **kw)),
        ('확인 1초 + 끝 판독', lambda v, c, k: adaptive(v, c, k, cf, end, **kw)),
        ('균일 1fps', lambda v, c, k: prev.uniform_reads(v, c, k, 1)),
    ]


def end_misses(videos, cands, reader):
    """Boundaries missed at ±5 s with no read after them: the 'not observed at the end' cause."""
    out = []
    for v in videos:
        st = reader(v, cands, base.seg_index)
        pred = [x for x, _ in prev.s4(st, True)]
        _, missed = bs.match_one_to_one(v['bounds'], pred, 5)
        last = max(st)
        out += [{'video': v['id'], 'boundary_s': round(b, 1), 'last_read_s': last, 'end_gap': b > last} for b in missed]
    return out


def figures(videos, cands, out):
    bs.apply()
    rc, end = CFG['recommended'], CFG['end_offset_s']
    kw = dict(floor_s=rc['floor_s'], refine_s=rc['refine_to_s'], win_s=rc['s1_window_s'], step_s=rc['s1_step_s'])
    by_id = {v['id']: v for v in videos}
    for k, vid in enumerate(CFG['timeline_videos'], start=1):
        v = by_id[vid]
        rows = []
        for name, e in (('기존 권고', None), ('기존 권고 + 끝 판독', end)):
            st = adaptive(v, cands, base.seg_index, None, e, **kw)
            rows.append((name, [x for x, _ in prev.s4(st, True)]))
        fig, ax = bs.timeline(v['bounds'], rows, v['dur'], tol=5, truth_label='사람 정답', score=False)
        for t, s in zip(ax.get_legend().get_texts()[1:3], ('예측 경계 (±5초 매칭)', '예측 경계 (매칭 안 됨)')):
            t.set_text(s)  # rows here are S4 boundaries, not S1 candidates
        lo = max(0, v['dur'] - CFG['timeline_window_s'])
        ax.set_xlim(lo, v['dur'])
        ticks = list(range(int(lo // 10 * 10 + 10), int(v['dur']) + 1, 10))
        ax.set_xticks(ticks, [f'{t // 60}:{t % 60:02d}' for t in ticks])
        bs.save(fig, out / f'timeline_end_{k}')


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
        for kind, rates in (('none', [0.0]), ('independent', n['independent_misread_rates'][1:]), ('burst', n['burst_misread_rates'])):
            for p in rates:
                seeds = [''] if kind == 'none' else n['seeds']
                for seed in seeds:
                    key = base.seg_index if kind == 'none' else base.noisy(p, seed) if kind == 'independent' else prev.burst(p, seed, n['burst_len_s'])
                    rows.append({'strategy': name, 'noise': kind, 'misread_rate': p, 'seed': seed, 'smoothing': True,
                                 **prev.evaluate(videos, cands, reader, key, True)})
    with (out / 'results.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    groups = {}
    for r in rows:
        groups.setdefault((r['strategy'], r['noise'], r['misread_rate']), []).append(r)
    metrics = ('frames_per_min', 'recall@1s', 'recall@5s', 'precision@5s')
    srows = [{'strategy': k[0], 'noise': k[1], 'misread_rate': k[2], 'seeds': len(rs),
              **{m: round(mean(x[m] for x in rs), 4) for m in metrics},
              **{f'{m}_range': f"{min(x[m] for x in rs)}~{max(x[m] for x in rs)}" for m in ('recall@5s', 'precision@5s')}}
             for k, rs in groups.items()]
    with (out / 'summary.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(srows[0].keys()))
        w.writeheader(); w.writerows(srows)
    misses = {name: end_misses(videos, cands, rd) for name, rd in readers()[:4]}
    (out / 'misses_no_noise.json').write_text(json.dumps(misses, ensure_ascii=False, indent=1), encoding='utf-8')
    figures(videos, cands, out)

    def git(*a):
        return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.strip()
    protocol = {
        'jira': CFG['jira'], 'run_id': args.run_id, 'executed_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'git_head': git('rev-parse', 'HEAD'), 'git_dirty_paths': git('status', '--porcelain', '--', str(HERE.relative_to(ROOT))).splitlines(),
        'code_sha256': base.sha256(__file__), 'config_sha256': base.sha256(HERE / 'config.yaml'),
        'prev_code_sha256': base.sha256(PREV_PATH), 'base_code_sha256': base.sha256(prev.BASE_PATH),
        'python': platform.python_version(),
        'inputs': {'dataset_manifest_sha256': base.sha256(ROOT / 'Dataset/manifest.csv'),
                   's1_predictions_sha256': base.sha256(s1_run / 'predictions.jsonl.gz'),
                   'videos': [{'oid': v['oid'], 'label_file': v['label_file'], 'label_sha256': v['label_sha256']} for v in videos]},
        'reference_status': 'user_assumed_gt_human_reviewed_personal (development-exposed 32 videos, not unseen test)',
        'model_calls': 0, 'paid_calls': 0,
        'oracle': 'S3 assumed perfect except simulated misreads; upper bound, not pipeline accuracy',
    }
    (out / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding='utf-8')
    for r in srows:
        print(f"{r['strategy']:<16} {r['noise']:<11} p={r['misread_rate']:<4} f/min {r['frames_per_min']:>6} "
              f"R@1 {r['recall@1s']:.4f} R@5 {r['recall@5s']:.4f} ({r['recall@5s_range']}) P@5 {r['precision@5s']:.4f} ({r['precision@5s_range']})")
    for name, ms in misses.items():
        print(name, 'missed', len(ms), 'end-gap', sum(m['end_gap'] for m in ms), [(m['video'], m['boundary_s']) for m in ms])


if __name__ == '__main__':
    main()
