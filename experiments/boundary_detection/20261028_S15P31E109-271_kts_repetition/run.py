"""Does KTS on 1fps embeddings merge repeated alternating actions before any LLM call?

Label-blind KTS on cached MobileNetV3-small 576-d embeddings (no new inference).
Two reference layers are kept apart: AI relabel drafts (unreviewed, action level)
and personal human-reviewed development16 (stage level, via tools/boundary_eval).
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


# ---------- KTS ----------

def kts_all_counts(e, max_cuts, min_len):
    """Optimal cosine-kernel KTS cuts for every cut count 0..max_cuts.

    Embeddings are L2-normalised so the linear kernel is cosine similarity; the
    segment cost is the within-segment kernel scatter sum K_ii - sum K_ij / len.
    Returns (cuts_by_count, cost_by_count) with cuts as sample indices starting a segment.
    """
    e = np.asarray(e, np.float64)
    e = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-12)
    n = len(e)
    p = np.vstack([np.zeros((1, e.shape[1])), e.cumsum(0)])
    q = np.r_[0., (e * e).sum(1).cumsum()]
    max_cuts = int(min(max_cuts, n // min_len - 1))
    if max_cuts < 0:
        return {0: []}, {0: 0.}
    # cost[a, b] for segment [a, b), only lengths >= min_len are finite.
    cost = np.full((n + 1, n + 1), np.inf)
    for b in range(min_len, n + 1):
        a = np.arange(0, b - min_len + 1)
        v = p[b] - p[a]
        cost[a, b] = np.maximum(0., q[b] - q[a] - (v * v).sum(1) / (b - a))
    dp = np.full((max_cuts + 2, n + 1), np.inf)
    back = np.full(dp.shape, -1, np.int64)
    dp[0, 0] = 0.
    cuts_by, cost_by = {}, {}
    for s in range(1, max_cuts + 2):  # s segments = s-1 cuts
        lo = s * min_len
        if lo > n:
            break
        # values[b, a] = dp[s-1, a] + cost[a, b]; vectorised over a for each b.
        prev = dp[s - 1]
        for b in range(lo, n + 1):
            vals = prev[:b] + cost[:b, b]
            j = int(np.argmin(vals))
            dp[s, b] = vals[j]
            back[s, b] = j
        if np.isfinite(dp[s, n]):
            b, cuts = n, []
            for ss in range(s, 0, -1):
                b = int(back[ss, b])
                if b > 0:
                    cuts.append(b)
            cuts_by[s - 1] = sorted(cuts)
            cost_by[s - 1] = float(dp[s, n])
    return cuts_by, cost_by


def penalty_choice(cost_by, n, c):
    # Potapov et al. 2014 model selection: L_m + C * m * (log(n/m) + 1).
    def g(m):
        return 0. if m == 0 else m * (np.log(n / m) + 1)
    return min(cost_by, key=lambda m: (cost_by[m] + c * g(m), m))


# ---------- repetition rule on AI relabel drafts ----------

def merge_repetition(segments, max_seg_s, min_alternation):
    """Merge (1) adjacent identical labels and (2) short A-B-A-B alternations.

    A run qualifies when it alternates between exactly two labels, every segment is
    at most max_seg_s long and the run has at least min_alternation segments. The run
    becomes one segment; its boundaries are removed. Returns (segments, windows).
    """
    segs = [dict(s) for s in segments]
    merged, same_label = [], []
    for s in segs:  # rule 1: same label continues (e.g. a new repetition count)
        if merged and merged[-1]['label'] == s['label'] and abs(merged[-1]['end'] - s['start']) < 1e-9:
            merged[-1]['end'] = s['end']
            same_label.append(float(s['start']))
        else:
            merged.append(s)
    out, windows, i = [], [], 0
    while i < len(merged):
        j = i
        if merged[i]['end'] - merged[i]['start'] <= max_seg_s:
            labels = {merged[i]['label']}
            while j + 1 < len(merged):
                nxt = merged[j + 1]
                if nxt['end'] - nxt['start'] > max_seg_s:
                    break
                cand = labels | {nxt['label']}
                if len(cand) > 2 or (j > i and nxt['label'] != merged[j - 1]['label']):
                    break
                labels = cand
                j += 1
        if j - i + 1 >= min_alternation and len({m['label'] for m in merged[i:j + 1]}) == 2:
            window = {'start': merged[i]['start'], 'end': merged[j]['end'],
                      'labels': sorted({m['label'] for m in merged[i:j + 1]}), 'segments': j - i + 1,
                      'removed_boundaries': [m['start'] for m in merged[i + 1:j + 1]]}
            windows.append(window)
            out.append({'start': window['start'], 'end': window['end'], 'label': ' / '.join(window['labels'])})
            i = j + 1
        else:
            out.append(merged[i])
            i += 1
    removed = set(same_label) | {float(t) for w in windows for t in w['removed_boundaries']}
    return out, windows, removed


# ---------- evaluation helpers ----------

def f1_pool(pairs_fn, items, tol):
    tp = fp = fn = 0
    for pred, ref in items:
        m = len(pairs_fn(pred, ref, tol))
        tp += m; fp += len(pred) - m; fn += len(ref) - m
    return {'tp': tp, 'fp': fp, 'fn': fn, 'f1': 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.,
            'precision': tp / (tp + fp) if tp + fp else 0., 'recall': tp / (tp + fn) if tp + fn else 0.}


def random_times(rng, times, k):
    # Same grid as KTS candidates (sample starts after the first), same count per video.
    grid = np.asarray(times[1:], np.float64)
    k = min(k, len(grid))
    return sorted(rng.choice(grid, size=k, replace=False).tolist()) if k else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--repo', default=str(HERE.parents[2]))
    # Data root and evaluator checkout may differ (sparse worktree vs full checkout).
    ap.add_argument('--evaluator', default=None)
    args = ap.parse_args()
    repo = Path(args.repo)
    evaluator = Path(args.evaluator or repo / 'tools/boundary_eval')
    cfg = yaml.safe_load((HERE / 'config.yaml').read_text(encoding='utf-8'))
    out = HERE / 'runs' / args.run
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(evaluator))
    import boundary_eval as be

    # Stage level: personal human-reviewed development16 only.
    refs = be.load_references(root=repo)
    assert not refs['excluded'], refs['excluded']
    human = {}
    for vid, ref in refs['videos'].items():
        f = repo / cfg['human_features'] / f'{vid}.npz'
        z = np.load(f)
        human[vid] = {'times': z['timestamps_s'], 'emb': z['embedding'], 'duration': ref['duration_s'],
                      'feature_sha256': sha_file(f)}

    # Action level: AI relabel drafts from the lane A audit page (unreviewed).
    audit_path = Path(cfg['audit_data'])
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    ai, excluded_ai = {}, {}
    for clip in audit['clips']:
        cid = clip['clip']
        f = next((repo / d / f'{cid}.npz' for d in cfg['ai_feature_dirs'] if (repo / d / f'{cid}.npz').exists()), None)
        if f is None:
            excluded_ai[cid[:12]] = 'no cached 576-d feature; not re-extracted (duration %.2fs)' % clip['duration_s']
            continue
        z = np.load(f)
        segs = clip['segments']
        # The audit page's own boundary list (checks[].i); segments also split at
        # unlabeled gaps and idle-to-idle rows, which the page does not count.
        bounds = sorted(float(x['i']) for x in clip['checks'])
        assert len(bounds) == clip['n_boundaries'], cid
        ai[cid[:12]] = {'times': z['timestamps_s'], 'emb': z['embedding'], 'duration': clip['duration_s'],
                        'segments': segs, 'boundaries': bounds, 'feature_path': str(f.relative_to(repo)),
                        'feature_sha256': sha_file(f), 'source': clip['source']}

    rates, pens, min_lens = cfg['rates_per_minute'], cfg['penalties'], cfg['min_len_samples']
    rng = np.random.default_rng(cfg['seed'])
    curves = []
    for min_len in min_lens:
        sols = {}
        for name, group in (('human', human), ('ai', ai)):
            for vid, v in group.items():
                n = len(v['times'])
                need = max(round(max(rates) * v['duration'] / 60), 1)
                cuts, costs = kts_all_counts(v['emb'], need, min_len)
                sols[(name, vid)] = (cuts, costs, n)

        def times_for(name, vid, m):
            cuts, _, _ = sols[(name, vid)]
            m = min(m, max(cuts))
            t = (human if name == 'human' else ai)[vid]['times']
            return [float(t[c]) for c in cuts[m]]

        selections = [('rate', r, lambda name, vid, r=r: round(r * (human if name == 'human' else ai)[vid]['duration'] / 60))
                      for r in rates]
        selections += [('penalty', c, lambda name, vid, c=c: penalty_choice(sols[(name, vid)][1], sols[(name, vid)][2], c))
                       for c in pens]
        for kind, value, choose in selections:
            row = {'min_len': min_len, 'selector': kind, 'value': value}
            hp = {vid: {'boundaries_s': times_for('human', vid, choose('human', vid))} for vid in human}
            stage = be.evaluate(hp, refs, tolerances=cfg['tolerances_s'])
            hdur = sum(v['duration'] for v in human.values())
            row['human_per_min'] = sum(len(x['boundaries_s']) for x in hp.values()) / hdur * 60
            row['stage_kts'] = {k: stage['micro'][k] for k in stage['micro']}
            # Same-count random on the same 1fps grid.
            draws = {str(t): [] for t in cfg['tolerances_s']}
            for _ in range(cfg['random_draws']):
                rp = {vid: {'boundaries_s': random_times(rng, human[vid]['times'], len(hp[vid]['boundaries_s']))} for vid in human}
                r = be.evaluate(rp, refs, tolerances=cfg['tolerances_s'])
                for k in draws:
                    draws[k].append(r['micro'][be.key(float(k))]['f1'])
            row['stage_random_f1'] = {be.key(float(k)): {'mean': float(np.mean(v)), 'p95': float(np.percentile(v, 95))} for k, v in draws.items()}
            ap_pred = {vid: times_for('ai', vid, choose('ai', vid)) for vid in ai}
            adur = sum(v['duration'] for v in ai.values())
            row['ai_per_min'] = sum(map(len, ap_pred.values())) / adur * 60
            items = [(ap_pred[v], ai[v]['boundaries']) for v in ai]
            row['action_kts'] = {be.key(t): f1_pool(be.match_boundaries, items, t) for t in cfg['tolerances_s']}
            adraws = {be.key(t): [] for t in cfg['tolerances_s']}
            for _ in range(cfg['random_draws']):
                ritems = [(random_times(rng, ai[v]['times'], len(ap_pred[v])), ai[v]['boundaries']) for v in ai]
                for t in cfg['tolerances_s']:
                    adraws[be.key(t)].append(f1_pool(be.match_boundaries, ritems, t)['f1'])
            row['action_random_f1'] = {k: {'mean': float(np.mean(v)), 'p95': float(np.percentile(v, 95))} for k, v in adraws.items()}
            row['ai_predictions_s'] = ap_pred
            curves.append(row)
        # Keep the full KTS solution count per video for repetition checks below.
        if min_len == min_lens[0]:
            primary = {k: v for k, v in sols.items()}

    # AI relabel and the repetition rule (action level; no human reference on these clips).
    adur = sum(v['duration'] for v in ai.values())
    rule, windows = {}, []
    for vid, v in ai.items():
        _, wins, removed = merge_repetition(v['segments'], cfg['rule']['max_segment_s'], cfg['rule']['min_alternation_segments'])
        rule[vid] = [b for b in v['boundaries'] if b not in removed]
        windows += [dict(w, clip=vid) for w in wins]
    relabel = {'per_min': sum(len(v['boundaries']) for v in ai.values()) / adur * 60}
    rule_row = {'per_min': sum(map(len, rule.values())) / adur * 60,
                'action_f1_vs_relabel': {be.key(t): f1_pool(be.match_boundaries, [(rule[v], ai[v]['boundaries']) for v in ai], t)
                                         for t in cfg['tolerances_s']},
                'boundaries_s': rule}

    # Repetition windows: does KTS put a cut strictly inside (edges excluded) at each density?
    rep = []
    for w in windows:
        v = ai[w['clip']]
        row = {**w, 'kts_interior_cuts': {}}
        for r in rates:
            m = round(r * v['duration'] / 60)
            cuts, _, _ = primary[('ai', w['clip'])]
            ts = [float(v['times'][c]) for c in cuts[min(m, max(cuts))]]
            inside = [t for t in ts if w['start'] + cfg['edge_margin_s'] < t < w['end'] - cfg['edge_margin_s']]
            row['kts_interior_cuts'][str(r)] = inside
            # Same count spread uniformly over the grid: expected cuts in the open interior.
            grid = np.asarray(v['times'][1:], np.float64)
            share = float(np.mean((grid > w['start'] + cfg['edge_margin_s']) & (grid < w['end'] - cfg['edge_margin_s']))) if len(grid) else 0.
            row.setdefault('random_interior_expected', {})[str(r)] = len(ts) * share
        rep.append(row)

    result = {'schema_version': 'robotable.kts-repetition.v1', 'created_at': now(), 'run': args.run,
              'new_model_calls': 0, 'code_sha256': sha_file(__file__), 'config_sha256': sha_file(HERE / 'config.yaml'),
              'evaluator_sha256': sha_file(evaluator / 'boundary_eval.py'),
              'references': {
                  'stage': {'kind': 'personal human-reviewed (per-segment reviewed:true)', 'videos': len(human),
                            'boundaries': sum(len(r['references_s']) for r in refs['videos'].values()),
                            'manifest_sha256': refs['manifest_sha256']},
                  'action': {'kind': 'AI relabel draft (unreviewed; not ground truth)', 'clips': len(ai),
                             'boundaries': sum(len(v['boundaries']) for v in ai.values()),
                             'audit_data': str(audit_path), 'audit_data_sha256': sha_file(audit_path)}},
              'excluded_ai_clips': excluded_ai,
              'features': {'human': {k: v['feature_sha256'] for k, v in human.items()},
                           'ai': {k: {'path': v['feature_path'], 'sha256': v['feature_sha256'], 'relabel_source': v['source']} for k, v in ai.items()}},
              'relabel': relabel, 'repetition_rule': rule_row, 'repetition_windows': rep, 'curves': curves}
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('done', out / 'result.json')


if __name__ == '__main__':
    main()
