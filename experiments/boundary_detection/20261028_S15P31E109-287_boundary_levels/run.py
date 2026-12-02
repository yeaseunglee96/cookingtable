"""How do method rankings change when boundary evaluation is split by level and kind?

Reference levels are kept apart: stage (personal human-reviewed development16, per-segment
reviewed:true via tools/boundary_eval) and action (AI relabel drafts, unreviewed, comparison only).
Every method row carries a same-count random baseline on the 1fps grid; the key number is
F1 minus the random mean. Cached features and stored predictions only.
"""
import argparse
import hashlib
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------- kind rules (written before scoring; see README section 3) ----------

# Stage labels are free English sentences; the boundary takes the kind of the step it starts.
# Checked in this order so "Add shrimp ... and finish" is an addition, "Stir-fry" is stirring.
STAGE_KINDS = [
    ('투입', r'^(add|adding)\b'),
    ('담기·마무리', r'\b(serve|serving|transfer|transferring|drain|set aside|plate)\b'),
    ('불·기구 조작', r'\b(turn|turning|adjust|adjusting|empty|prepare|clear|tilt|tilting)\b'),
    ('젓기·볶기', r'\b(mix|mixing|stir|stirring|string|toss|press|pressing)|stir-fr'),
    ('익히기·방치', r'\b(cook|cooking|heat|heating|preheat|preheating|leav|simmer|boil|scramble)'),
]

# Action labels are "verb · object"; the verb stem decides the kind of the action that starts.
ACTION_KINDS = {
    '자르기·손질': {'cut', 'slice', 'slicing', 'sever', 'grate', 'peel', 'trim', 'shave', 'scrape', 'separate'},
    '집기·놓기·옮기기': {'reach', 'reaching', 'grasp', 'grip', 'grab', 'pick', 'picking', 'lift', 'lifting', 'place',
                   'placing', 'position', 'positioning', 'repositioning', 'transfer', 'transport', 'carry', 'move',
                   'deposit', 'depositing', 'drop', 'release', 'remove', 'discard', 'gather', 'gathering', 'arrange',
                   'lay', 'withdraw', 'retract', 'enter', 'adjust', 'adjusting', 'align', 'regrip', 'hold', 'holding',
                   'loaded', 'open'},
    '투입·뿌리기': {'add', 'pour', 'sprinkling'},
    '닦기·정리': {'wipe', 'wiping', 'pat', 'clean', 'clear', 'spread', 'wrap', 'unwrap'},
    '대기·몸짓': {'idle', 'pause', 'rest', 'gesture', 'present', 'point', 'touch', 'inspect', 'clasp'},
}


def stage_kind(label):
    s = label.strip().lower()
    return next((k for k, pat in STAGE_KINDS if re.search(pat, s)), '기타')


def action_verb(label):
    return label.split('·')[0].strip().lower().split()[0].split('_')[0] if label.strip() else ''


def action_kind(label):
    v = action_verb(label)
    return next((k for k, verbs in ACTION_KINDS.items() if v in verbs), '기타')


# ---------- signals ----------

def unit(e):
    e = np.asarray(e, np.float64)
    return e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-12)


def self_similarity_contrast(e, half_window, max_lag):
    """contrast(t) = max_{lag>=2} S(lag) - S(1), S(lag) = local mean cos(e_i, e_{i+lag}).

    A-B-A-B alternation makes a frame two or more steps away look more like the current
    one than the very next frame does; a steady scene or a slow drift does not.
    """
    e = unit(e)
    n = len(e)
    out = np.full(n, np.nan)
    if n < max_lag + 2:
        return out
    sims = {lag: (e[:-lag] * e[lag:]).sum(1) for lag in range(1, max_lag + 1)}
    for t in range(n):
        lo, hi = max(0, t - half_window), t + half_window + 1
        s = {}
        for lag, v in sims.items():
            seg = v[lo:min(hi, n - lag)]
            if len(seg):
                s[lag] = float(seg.mean())
        if 1 in s and len(s) > 1:
            out[t] = max(v for lag, v in s.items() if lag >= 2) - s[1]
    return out


def repetitive_windows(times, contrast, threshold, min_run):
    on = np.nan_to_num(contrast, nan=-np.inf) > threshold
    wins, i = [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j + 1 < len(on) and on[j + 1]:
                j += 1
            if j - i + 1 >= min_run:
                wins.append((float(times[i]), float(times[j])))
            i = j + 1
        else:
            i += 1
    return wins


def suppress(cuts, windows, margin):
    return [t for t in cuts if not any(a + margin < t < b - margin for a, b in windows)]


def peaks(times, scores, valid, threshold, nms_s):
    s = np.where(valid, scores, -np.inf)
    cand = [i for i in range(len(s)) if s[i] >= threshold and (i == 0 or s[i] >= s[i - 1]) and (i == len(s) - 1 or s[i] >= s[i + 1])]
    keep = []
    for i in sorted(cand, key=lambda i: (-s[i], i)):
        if all(abs(times[i] - times[j]) > nms_s for j in keep):
            keep.append(i)
    return sorted(float(times[i]) for i in keep)


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    if not len(pos) or not len(neg):
        return None
    allv = np.r_[pos, neg]
    ranks = allv.argsort().argsort() + 1.
    # Average ranks for ties.
    for v in np.unique(allv):
        m = allv == v
        ranks[m] = ranks[m].mean()
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


# ---------- scoring ----------

def score(be, pred, refs, kinds, tolerances):
    """Pooled F1 per tolerance and pooled recall per reference kind (one matching over all refs).

    Same rule as tools/boundary_eval (S15P31E109-270): a video with no prediction entry is left
    out of the pool and reported as missing, not scored as all-missed. An empty list is a real
    "no boundaries" prediction and is scored.
    """
    out = {}
    for t in tolerances:
        tp = fp = fn = 0
        hit = {}
        for vid in refs:
            if vid not in pred:
                continue
            p, r = pred[vid], refs[vid]
            pairs = be.match_boundaries(p, r, t)
            m = {b for _, b in pairs}
            tp += len(pairs); fp += len(p) - len(pairs); fn += len(r) - len(pairs)
            for b in r:
                k = kinds[vid][b]
                h = hit.setdefault(k, [0, 0]); h[1] += 1; h[0] += b in m
        out[be.key(t)] = {**be.counts_metric(tp, fp, fn), 'recall_by_kind': {k: v[0] / v[1] for k, v in hit.items()},
                          'count_by_kind': {k: v[1] for k, v in hit.items()}}
    return out


def random_times(rng, times, k):
    grid = np.asarray(times[1:], np.float64)
    k = min(k, len(grid))
    return sorted(rng.choice(grid, size=k, replace=False).tolist()) if k else []


def with_random(be, rng, pred, refs, kinds, grids, cfg):
    real = score(be, pred, refs, kinds, cfg['tolerances_s'])
    # The baseline draws only where the method predicted, so both sides cover the same videos.
    evaluated = [v for v in refs if v in pred]
    draws = [score(be, {v: random_times(rng, grids[v], len(pred[v])) for v in evaluated}, refs, kinds, cfg['tolerances_s'])
             for _ in range(cfg['random_draws'])]
    for t, row in real.items():
        f = np.array([d[t]['f1'] for d in draws])
        row['random_f1'] = {'mean': float(f.mean()), 'p95': float(np.percentile(f, 95)), 'sd': float(f.std())}
        row['lift_f1'] = row['f1'] - float(f.mean())
        row['ratio_f1'] = row['f1'] / float(f.mean()) if f.mean() > 0 else None
        row['share_random_ge'] = float(np.mean(f >= row['f1']))
        row['random_recall_by_kind'] = {k: float(np.mean([d[t]['recall_by_kind'][k] for d in draws])) for k in row['recall_by_kind']}
        row['lift_recall_by_kind'] = {k: row['recall_by_kind'][k] - row['random_recall_by_kind'][k] for k in row['recall_by_kind']}
    dur = sum(grids[v][-1] + 1 for v in evaluated)
    return {'per_min': sum(len(pred[v]) for v in evaluated) / dur * 60 if dur else None, 'videos_with_predictions': len(evaluated),
            'coverage': {'evaluated': len(evaluated), 'missing_prediction': [v for v in refs if v not in pred]},
            'metrics': real}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--repo', required=True, help='data checkout (features, stored predictions)')
    ap.add_argument('--evaluator', default=str(HERE.parents[2] / 'tools/boundary_eval'))
    a = ap.parse_args()
    repo = Path(a.repo)
    cfg = yaml.safe_load((HERE / 'config.yaml').read_text(encoding='utf-8'))
    out = HERE / 'runs' / a.run
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, a.evaluator)
    import boundary_eval as be
    spec = importlib.util.spec_from_file_location('k271', (HERE / cfg['kts_code']).resolve())
    k271 = importlib.util.module_from_spec(spec); spec.loader.exec_module(k271)
    rng = np.random.default_rng(cfg['seed'])
    tols = cfg['tolerances_s']
    ss = cfg['self_similarity']

    # ----- stage level: human-reviewed development16 -----
    refs = be.load_references(root=repo)
    assert not refs['excluded'], refs['excluded']
    import csv
    with (repo / 'Dataset/manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = {r['video_id']: r for r in csv.DictReader(f)}
    H = {}
    for vid, ref in refs['videos'].items():
        z = np.load(repo / cfg['human_features'] / f'{vid}.npz')
        segs = sorted(be.read_csv_segments(repo / rows[vid]['annotation_path']), key=lambda s: s['start_s'])
        starts = {float(s['start_s']): s['label'] for s in segs}
        kinds = {b: stage_kind(starts[b]) for b in ref['references_s']}
        H[vid] = {'times': z['timestamps_s'], 'emb': z['embedding'], 'refs': ref['references_s'], 'kinds': kinds,
                  'labels': {b: starts[b] for b in ref['references_s']}}
    stored_h = json.loads((repo / cfg['human_stored_predictions']).read_text(encoding='utf-8'))

    # ----- action level: AI relabel drafts (unreviewed) -----
    audit = json.loads((HERE / cfg['audit_data']).read_text(encoding='utf-8'))
    alloc = {x['clip_sha256']: x['allocation'] for x in json.loads((repo / cfg['ai100_allocation']).read_text(encoding='utf-8'))}
    sup = {c['clip_sha256']: c for c in json.loads((repo / cfg['ai100_supervision']).read_text(encoding='utf-8'))['clips']}
    stored_a = {x['id']: x for x in json.loads((repo / cfg['ai_stored_predictions']).read_text(encoding='utf-8'))['strict']}
    hgb = np.load(repo / cfg['hgb_scores'])
    A = {}
    for clip in audit['clips']:
        cid = clip['clip']
        f = next(repo / d / f'{cid}.npz' for d in cfg['ai_feature_dirs'] if (repo / d / f'{cid}.npz').exists())
        z = np.load(f, allow_pickle=False)
        segs = clip['segments']
        bounds = sorted(float(x['i']) for x in clip['checks'])
        assert len(bounds) == clip['n_boundaries']
        by_start = {float(s['start']): s for s in segs}
        by_end = {float(s['end']): s for s in segs}
        _, wins, removed = k271.merge_repetition(segs, cfg['rule']['max_segment_s'], cfg['rule']['min_alternation_segments'])
        kinds, rule_kind, short_side = {}, {}, {}
        for b in bounds:
            right, left = by_start[b], by_end.get(b)
            kinds[b] = action_kind(right['label'])
            short = (right['end'] - right['start'] < cfg['short_segment_s']) or (left is not None and left['end'] - left['start'] < cfg['short_segment_s'])
            # Kind label gives repetition priority; the 2-tier level below uses the short flag on its own.
            short_side[b] = bool(short)
            rule_kind[b] = '반복 안 교대' if b in removed else ('짧은 구간(2초 미만) 옆' if short else '그 밖')
        A[cid[:12]] = {'id': cid, 'times': z['timestamps_s'], 'emb': z['embedding'], 'valid': z['difference_valid'],
                       'refs': bounds, 'kinds': kinds, 'rule_kinds': rule_kind, 'short_side': short_side, 'removed': removed, 'windows': wins,
                       'split': alloc.get(cid), 'feature_path': f.relative_to(repo).as_posix(), 'feature_sha256': sha_file(f),
                       'ai100_refs': [float(b['at_s']) for b in sup[cid]['boundary_candidates']],
                       'stored': stored_a[cid]['predictions'], 'stored_eligible_samples': stored_a[cid]['eligible_samples'],
                       'hgb': hgb[cid], 'source': clip['source']}

    # ----- method predictions on both levels -----
    # One DP up to the highest rate gives the optimal cuts for every lower count too.
    top = max(cfg['kts_rates_per_minute'])
    sols = {}
    for lvl, group in (('H', H), ('A', A)):
        for vid, v in group.items():
            sols[(lvl, vid)] = k271.kts_all_counts(v['emb'], max(round(top * (v['times'][-1] + 1) / 60), 1), cfg['kts_min_len_samples'])[0]

    def kts(lvl, group, rate):
        res = {}
        for vid, v in group.items():
            m = max(round(rate * (v['times'][-1] + 1) / 60), 1)
            cuts = sols[(lvl, vid)]
            res[vid] = [float(v['times'][c]) for c in cuts[min(m, max(cuts))]]
        return res

    contrast = {('H', v): self_similarity_contrast(x['emb'], ss['half_window'], ss['max_lag']) for v, x in H.items()}
    contrast.update({('A', v): self_similarity_contrast(x['emb'], ss['half_window'], ss['max_lag']) for v, x in A.items()})
    ss_windows = {k: repetitive_windows((H if k[0] == 'H' else A)[k[1]]['times'], c, ss['threshold'], ss['min_run']) for k, c in contrast.items()}

    methods = {'H': {}, 'A': {}}
    for lvl, group in (('H', H), ('A', A)):
        for r in cfg['kts_rates_per_minute']:
            methods[lvl][f'KTS 분당 {r}'] = kts(lvl, group, r)
        methods[lvl]['KTS 분당 20 + 자기 유사성 반복 억제'] = {
            v: suppress(p, ss_windows[(lvl, v)], ss['edge_margin_s']) for v, p in methods[lvl]['KTS 분당 20'].items()}
    by_id = {x['id']: x for x in stored_h['baseline']['per_clip']}
    by_id_m = {x['id']: x for x in stored_h['mobile']['per_clip']}
    methods['H']['차분 TCN (저장 예측)'] = {v: by_id[v]['predictions_s'] for v in H}
    methods['H']['차분 TCN + 확인기 (저장 예측)'] = {v: by_id_m[v]['predictions_s'] for v in H}
    methods['A']['차분 TCN (저장 예측, 지원 구간만)'] = {v: x['stored']['baseline'] for v, x in A.items()}
    methods['A']['차분 TCN + 확인기 (저장 예측, 지원 구간만)'] = {v: x['stored']['mobile'] for v, x in A.items()}
    methods['A']['HGB leaves15 (저장 점수, 학습 분할)'] = {
        v: peaks(x['times'], x['hgb'], x['valid'], cfg['hgb']['threshold'], cfg['hgb']['nms_s']) for v, x in A.items()}
    methods['A']['AI100 기존 AI 라벨 (비교 대상)'] = {v: x['ai100_refs'] for v, x in A.items()}

    levels = {
        '단계 (사람 검수 16편)': ('H', {v: x['refs'] for v, x in H.items()}, {v: x['kinds'] for v, x in H.items()}),
        '동작 (AI 재라벨 10클립)': ('A', {v: x['refs'] for v, x in A.items()}, {v: x['kinds'] for v, x in A.items()}),
        '동작·규칙별 (AI 재라벨 10클립)': ('A', {v: x['refs'] for v, x in A.items()}, {v: x['rule_kinds'] for v, x in A.items()}),
        '동작, 2초 미만 옆 제외 (AI 재라벨)': ('A', {v: [b for b in x['refs'] if not x['short_side'][b]] for v, x in A.items()},
                                     {v: {b: x['kinds'][b] for b in x['refs']} for v, x in A.items()}),
        '동작, 반복 묶은 뒤 (AI 재라벨)': ('A', {v: [b for b in x['refs'] if b not in x['removed']] for v, x in A.items()},
                                  {v: {b: x['kinds'][b] for b in x['refs']} for v, x in A.items()}),
    }
    table = []
    for name, (lvl, rr, kk) in levels.items():
        group = H if lvl == 'H' else A
        grids = {v: x['times'] for v, x in group.items()}
        for mname, pred in methods[lvl].items():
            row = with_random(be, rng, pred, rr, kk, grids, cfg)
            table.append({'level': name, 'method': mname, **row})
            print(name, mname, round(row['per_min'], 2), {t: round(m['lift_f1'], 3) for t, m in row['metrics'].items()}, flush=True)
        # Reference density on its own (a method that matches the density but not the timing scores the random mean).
    density = {name: sum(map(len, rr.values())) / sum((H if lvl == 'H' else A)[v]['times'][-1] + 1 for v in rr) * 60
               for name, (lvl, rr, _) in levels.items()}

    # Self-similarity signal vs the 271 repetition windows taken from AI labels (label-blind signal, label-derived target).
    pos, neg = [], []
    for v, x in A.items():
        c = contrast[('A', v)]
        inside = np.zeros(len(x['times']), bool)
        for w in x['windows']:
            inside |= (x['times'] >= w['start']) & (x['times'] < w['end'])
        ok = ~np.isnan(c)
        pos += c[ok & inside].tolist(); neg += c[ok & ~inside].tolist()
    signal = {'auc_inside_vs_outside_271_windows': auc(pos, neg), 'samples_inside': len(pos), 'samples_outside': len(neg),
              'windows_271': sum(len(x['windows']) for x in A.values()),
              'detected_windows': {f'{k[0]}:{k[1]}': w for k, w in ss_windows.items() if w},
              'detected_share_of_time': {lvl: float(sum(b - a + 1 for k, ws in ss_windows.items() if k[0] == lvl for a, b in ws) /
                                                    sum(x['times'][-1] + 1 for x in (H if lvl == 'H' else A).values())) for lvl in 'HA'}}

    kind_counts = {'stage': {}, 'action': {}, 'action_rule': {}}
    for x in H.values():
        for k in x['kinds'].values():
            kind_counts['stage'][k] = kind_counts['stage'].get(k, 0) + 1
    for x in A.values():
        for k in x['kinds'].values():
            kind_counts['action'][k] = kind_counts['action'].get(k, 0) + 1
        for k in x['rule_kinds'].values():
            kind_counts['action_rule'][k] = kind_counts['action_rule'].get(k, 0) + 1
    label_kinds = {'stage': sorted({(x['labels'][b], x['kinds'][b]) for x in H.values() for b in x['refs']}),
                   'action_verbs': sorted({(action_verb(s['label']), action_kind(s['label'])) for c in audit['clips'] for s in c['segments']})}

    result = {'schema_version': 'robotable.boundary-levels.v1', 'created_at': datetime.now(timezone.utc).isoformat(), 'run': a.run,
              'new_model_calls': 0, 'training': 'none', 'code_sha256': sha_file(__file__), 'config_sha256': sha_file(HERE / 'config.yaml'),
              'evaluator_sha256': sha_file(Path(a.evaluator) / 'boundary_eval.py'), 'kts_code_sha256': sha_file((HERE / cfg['kts_code']).resolve()),
              'references': {
                  'stage': {'kind': 'personal human-reviewed (per-segment reviewed:true)', 'videos': len(H),
                            'boundaries': sum(len(x['refs']) for x in H.values()), 'manifest_sha256': refs['manifest_sha256'],
                            'exposure': 'development16, already used for earlier selection; not an independent test'},
                  'action': {'kind': 'AI relabel draft (unreviewed; comparison only, not ground truth)', 'clips': len(A),
                             'boundaries': sum(len(x['refs']) for x in A.values()), 'audit_data_sha256': sha_file(HERE / cfg['audit_data']),
                             'ai100_split': {v: x['split'] for v, x in A.items()}}},
              'inputs_sha256': {k: sha_file(repo / cfg[k]) for k in ('human_stored_predictions', 'ai_stored_predictions', 'hgb_scores', 'ai100_supervision', 'ai100_allocation')},
              'features': {'human': {v: sha_file(repo / cfg['human_features'] / f'{v}.npz') for v in H},
                           'ai': {v: {'path': x['feature_path'], 'sha256': x['feature_sha256'], 'relabel_source': x['source'],
                                      'tcn_eligible_samples': x['stored_eligible_samples'], 'samples': len(x['times'])} for v, x in A.items()}},
              'reference_density_per_min': density, 'kind_counts': kind_counts, 'label_kinds': label_kinds,
              'self_similarity': signal, 'table': table,
              'predictions': {lvl: {m: p for m, p in ms.items()} for lvl, ms in methods.items()}}
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('done', out / 'result.json')


if __name__ == '__main__':
    main()
