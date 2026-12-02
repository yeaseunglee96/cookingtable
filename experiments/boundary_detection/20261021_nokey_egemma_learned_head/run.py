"""Ablation rows B/C/D: the -91 learned TCN head on frozen EmbeddingGemma-2 1fps features.

    python run.py train --run 20261021_bcd_v1        # OOF scores, candidates/, A at matched frames
    (cd ../20261020_s1bench_unified && python -m s1bench evaluate --out <run dir> --tolerances 0.5,1,3,5)
    python run.py report --run 20261021_bcd_v1       # tables + group bootstrap -> results.md

No feature extraction and no model API calls. Labels of a test fold are never read while its
scores or candidates are produced; they are read only by `s1bench evaluate` and `report`.
"""
import argparse
import csv
import hashlib
import json
import platform
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UNIFIED = ROOT / 'experiments/boundary_detection/20261020_s1bench_unified'
EXP91 = ROOT / 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
FEATURES = UNIFIED / 'runs/20261019_unified/features'
BASE_CANDIDATES = UNIFIED / 'runs/20261019_unified/candidates'
TAG = 'egemma2_280tok_full_1fps_fp32'
sys.path.insert(0, str(UNIFIED))
from s1bench.dataset import load_boundaries, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402
from s1bench.methods import budget_counts, ranked_peaks, take  # noqa: E402

VARIANTS = ['B', 'C', 'D', 'BC']
BASELINES = ['uniform', 'ptt_rbf_pelt_budget', 'egemma_kts_1fps', 'ptt_l2_pelt_budget', 'ptt_rbf_tree']
REFERENCE = 'ptt_rbf_pelt_budget'
K_TSM = 8
DELTAS = [1, 2, 4]


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def dump(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


# --- inputs -----------------------------------------------------------------

def variant_inputs(frames):
    e = frames / np.maximum(np.linalg.norm(frames, axis=1, keepdims=True), 1e-6)
    n = len(e)
    idx = np.arange(n)
    at = lambda j: e[np.clip(idx + j, 0, n - 1)]
    tsm = np.stack([np.sum(e * at(j), axis=1) for j in range(-K_TSM, K_TSM + 1) if j], axis=1)
    delta = np.concatenate([at(d) - at(-d) for d in DELTAS], axis=1)
    return {'B': e, 'C': tsm, 'D': np.concatenate([tsm, delta], axis=1), 'BC': np.concatenate([e, tsm], axis=1)}


def fold_map():
    """-91 fold per Dataset video: oid -> -91 cohort source_group -> -91 fold."""
    protocol = json.loads((EXP91 / 'runs/20261020_full41_dino_v2/protocol.json').read_text(encoding='utf-8'))
    cohort = json.loads((EXP91 / 'runs/20261020_cohort_audit_v2/cohort.json').read_text(encoding='utf-8'))
    group = {v['oid']: v['source_group'] for v in cohort['videos']}
    return protocol['folds'], group


def annotators():
    with (ROOT / 'Dataset/manifest.csv').open(encoding='utf-8', newline='') as f:
        return {r['video_id']: r['annotator'] for r in csv.DictReader(f)}


def load_items(exclude_annotators=(), exclude_videos=()):
    folds, group91 = fold_map()
    who = annotators()
    items = []
    for s in load_manifest(ROOT):
        if who[s.video_id] in exclude_annotators or s.video_id in exclude_videos:
            continue
        path = FEATURES / f'{s.video_id}.{TAG}.npz'
        with np.load(path) as data:
            frames = data['frames'].astype(np.float64)
            times = data['timestamps'].astype(float)
        base = json.loads((BASE_CANDIDATES / f'{s.video_id}.json').read_text(encoding='utf-8'))
        assert np.allclose(times, np.arange(len(times)))
        g91 = group91[s.oid.removeprefix('sha256:')]
        items.append(dict(sample=s, id=s.video_id, group=s.source_group, group91=g91, fold=folds[g91],
                          times=times, x=variant_inputs(frames), duration=base['duration_decoded_s'],
                          counts=base['budget_counts'], base=base, feature=dict(path=path.relative_to(ROOT).as_posix(), sha256=sha(path))))
    # Each Dataset source group must sit in exactly one -91 fold.
    by_group = {}
    for it in items:
        by_group.setdefault(it['group'], set()).add(it['fold'])
    assert all(len(v) == 1 for v in by_group.values())
    return items


def attach_targets(items):
    """Training/validation targets; called only for videos outside the test fold."""
    for it in items:
        if 'y' in it:
            continue
        b = np.asarray(load_boundaries(it['sample'], 'starts'))
        it['gt'] = b.tolist()
        it['y'] = (np.exp(-0.5 * (it['times'][:, None] - b[None]) ** 2).max(axis=1) if len(b) else np.zeros(len(it['times']))).astype(np.float32)


# --- model (train_v2.Head, temporal=True) -------------------------------------

class Head(nn.Module):
    def __init__(self, dim):
        super().__init__()
        self.input = nn.Conv1d(dim, 32, 1)
        self.layers = nn.ModuleList([nn.Conv1d(32, 32, 3, padding=d, dilation=d) for d in [1, 2, 4]])
        self.output = nn.Conv1d(32, 1, 1)

    def forward(self, x):
        h = F.gelu(self.input(x))
        for layer in self.layers:
            h = h + F.gelu(layer(h))
        return self.output(h).squeeze(1)


def predict(model, items, key, mean, std):
    out = {}
    with torch.inference_mode():
        for it in items:
            x = np.clip((it['x'][key] - mean) / std, -10, 10).astype(np.float32)
            out[it['id']] = torch.sigmoid(model(torch.from_numpy(x.T.copy()).unsqueeze(0).cuda()))[0].cpu().numpy()
    return out


def candidates_from(score, it):
    return take(it['times'], ranked_peaks(it['times'], score, gap=3), it['counts'])


def validation_f1(items, scores):
    vals = []
    for budget in ['2', '4', '8']:
        for tol in [1.0, 3.0]:
            found = labels = cands = 0
            for it in items:
                c = candidates_from(scores[it['id']], it)[budget]
                found += match(it['gt'], c, tol)['found']
                labels += len(it['gt'])
                cands += len(c)
            p, r = found / max(cands, 1), found / max(labels, 1)
            vals.append(2 * p * r / (p + r) if p and r else 0.)
    return float(np.mean(vals))


def fit(train, val, key, seed, steps):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)
    joined = np.concatenate([it['x'][key] for it in train])
    mean, std = joined.mean(axis=0), np.maximum(joined.std(axis=0), .01)
    model = Head(len(mean)).cuda()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=5e-3)
    positive = float(sum(it['y'].sum() for it in train))
    total = sum(len(it['y']) for it in train)
    weight = torch.tensor(min(30., (total - positive) / max(positive, 1.)), device='cuda')
    prepared = [(torch.from_numpy(np.clip((it['x'][key] - mean) / std, -10, 10).T.astype(np.float32).copy()).cuda(),
                 torch.from_numpy(it['y']).cuda()) for it in train]
    rng = np.random.default_rng(seed)
    best, state, best_step, history = -1., None, 0, []
    for step in range(1, steps + 1):
        model.train()
        xs, ys, ms = [], [], []
        for _ in range(8):
            x, y = prepared[int(rng.integers(len(prepared)))]
            length = 128
            begin = int(rng.integers(max(1, x.shape[1] - length + 1)))
            xx, yy = x[:, begin:begin + length], y[begin:begin + length]
            pad = length - len(yy)
            xs.append(F.pad(xx, (0, pad))); ys.append(F.pad(yy, (0, pad)))
            ms.append(F.pad(torch.ones_like(yy), (0, pad)))
        logits, target, mask = model(torch.stack(xs)), torch.stack(ys), torch.stack(ms)
        loss = (F.binary_cross_entropy_with_logits(logits, target, reduction='none', pos_weight=weight) * mask).sum() / mask.sum().clamp_min(1)
        optimizer.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 5); optimizer.step()
        if step % 60 == 0 or step == steps:
            model.eval()
            value = validation_f1(val, predict(model, val, key, mean, std))
            history.append(dict(step=step, loss=float(loss.detach().cpu()), validation_f1=value))
            if value > best:
                best, best_step = value, step
                state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(state); model.eval()
    params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return model, mean, std, dict(best_validation_f1=best, best_step=best_step, history=history,
                                  trainable_parameters=params, positive_weight=float(weight.cpu()))


# --- -91 observation metric A -------------------------------------------------

def boundary_hits(selected_times, boundaries):
    """Copied from -91 train_v2.boundary_hits."""
    times = np.sort(np.asarray(selected_times))
    b = np.asarray(boundaries)
    hit = np.zeros(len(b), dtype=bool)
    if len(times) < 2:
        return hit
    j = np.searchsorted(times, b, side='left')
    valid = (j > 0) & (j < len(times))
    k = j[valid]
    hit[valid] = (times[k] - times[k - 1] <= 1. + 1e-9) & (times[k - 1] < b[valid]) & (b[valid] <= times[k])
    return hit


def frame_order(score):
    """-91 order_frames on 1fps centres: frames c-0.5/c+0.5 of a 2fps grid, peaks first."""
    s = np.asarray(score)
    n = len(s)
    centers = np.arange(1, n - 1)
    peaks = centers[(s[centers] >= s[centers - 1]) & (s[centers] > s[centers + 1])]
    ranked = lambda a: sorted(a, key=lambda i: (-float(s[i]), int(i)))
    seen, order = set(), []
    for c in ranked(peaks) + ranked(centers):
        for f in (c - .5, c + .5):
            if f not in seen:
                seen.add(f); order.append(f)
    return order


# --- commands -----------------------------------------------------------------

def train(args):
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    out = HERE / 'runs' / args.run
    if out.exists():
        raise SystemExit('run exists: ' + str(out))
    (out / 'candidates').mkdir(parents=True)
    items = load_items(args.exclude_annotators, args.exclude_videos)
    protocol = dict(exclude_annotators=args.exclude_annotators, exclude_videos=args.exclude_videos,
                    video_ids=[it['id'] for it in items], jira=None, status='running', code_sha256=sha(__file__), config_sha256=sha(HERE / 'config.yaml'),
                    python=platform.python_version(), torch=torch.__version__, device=torch.cuda.get_device_name(),
                    s1bench_copy=UNIFIED.relative_to(ROOT).as_posix(), features=[it['feature'] for it in items],
                    folds={it['id']: it['fold'] for it in items}, steps=args.steps, seeds=args.seeds, variants=VARIANTS,
                    paid_model_calls=0, labels_of_test_fold_read_during_prediction=False,
                    evaluation_status='grouped CV on development data already used for method selection; not held-out')
    dump(out / 'protocol.json', protocol)
    oof = {v: {} for v in VARIANTS}
    receipts = []
    for v in VARIANTS:
        ens = {it['id']: [] for it in items}
        for fold in range(4):
            test = [it for it in items if it['fold'] == fold]
            val = [it for it in items if it['fold'] == (fold + 1) % 4]
            tr = [it for it in items if it['fold'] not in (fold, (fold + 1) % 4)]
            assert {it['group'] for it in tr}.isdisjoint({it['group'] for it in val + test})
            attach_targets(tr + val)
            for seed in args.seeds:
                t0 = time.perf_counter()
                model, mean, std, rec = fit(tr, val, v, seed, args.steps)
                for vid, s in predict(model, test, v, mean, std).items():
                    ens[vid].append(s)
                rec.update(variant=v, fold=fold, seed=seed, input_dim=int(len(mean)), seconds=round(time.perf_counter() - t0, 2),
                           train_ids=[it['id'] for it in tr], validation_ids=[it['id'] for it in val], test_ids=[it['id'] for it in test])
                receipts.append(rec)
                print(json.dumps({k: rec[k] for k in ['variant', 'fold', 'seed', 'best_validation_f1', 'best_step', 'trainable_parameters', 'seconds']}), flush=True)
                del model
        oof[v] = {k: np.mean(s, axis=0) for k, s in ens.items()}
        np.savez_compressed(out / f'oof_scores_{v}.npz', **oof[v])
    dump(out / 'training_receipts.json', receipts)
    # Candidate files: learned rows from OOF scores, baselines copied verbatim from the unified run.
    for it in items:
        rec = dict(video_id=it['id'], oid=it['sample'].oid, annotation_sha256=it['sample'].annotation_sha256,
                   duration_decoded_s=it['duration'], budget_counts=it['counts'], methods={},
                   meta=dict(egemma_features=TAG, baselines_copied_from=(BASE_CANDIDATES / f"{it['id']}.json").relative_to(ROOT).as_posix(),
                             baseline_source_sha256=sha(BASE_CANDIDATES / f"{it['id']}.json")))
        for v in VARIANTS:
            rec['methods'][f'egemma_head_{v}_tcn'] = candidates_from(oof[v][it['id']], it)
        for b in BASELINES:
            rec['methods'][b] = it['base']['methods'][b]
        dump(out / 'candidates' / f"{it['id']}.json", rec)
    # Frame orders for A (label-blind); scored in `report`.
    dump(out / 'frame_orders.json', {v: {it['id']: frame_order(oof[v][it['id']]) for it in items} for v in VARIANTS})
    protocol.update(status='completed', trainable_parameters={v: next(r['trainable_parameters'] for r in receipts if r['variant'] == v) for v in VARIANTS})
    dump(out / 'protocol.json', protocol)
    print('done', out)


def group_bootstrap(per_video, groups, reps, seed):
    """per_video: {method: {vid: (found, cands, labels, f1)}}; returns CI of difference vs REFERENCE."""
    vids = sorted(groups)
    ug = sorted(set(groups.values()))
    members = {g: [v for v in vids if groups[v] == g] for g in ug}
    rng = np.random.default_rng(seed)
    draws = [sum((members[g] for g in rng.choice(ug, len(ug))), []) for _ in range(reps)]

    def stats(m, sel):
        f = sum(per_video[m][v][0] for v in sel); c = sum(per_video[m][v][1] for v in sel); l = sum(per_video[m][v][2] for v in sel)
        p, r = f / max(c, 1), f / max(l, 1)
        return (2 * p * r / (p + r) if p and r else 0.), float(np.mean([per_video[m][v][3] for v in sel]))

    out = {}
    for m in per_video:
        if m == REFERENCE:
            continue
        point = np.subtract(stats(m, vids), stats(REFERENCE, vids))
        d = np.array([np.subtract(stats(m, s), stats(REFERENCE, s)) for s in draws])
        wins = sum(per_video[m][v][3] > per_video[REFERENCE][v][3] for v in vids)
        losses = sum(per_video[m][v][3] < per_video[REFERENCE][v][3] for v in vids)
        out[m] = dict(pooled_f1_diff=float(point[0]), pooled_ci=np.percentile(d[:, 0], [2.5, 97.5]).tolist(),
                      macro_f1_diff=float(point[1]), macro_ci=np.percentile(d[:, 1], [2.5, 97.5]).tolist(),
                      video_wins=int(wins), video_losses=int(losses))
    return out


def report(args):
    out = HERE / 'runs' / args.run
    metrics = json.loads((out / 'metrics_starts.json').read_text(encoding='utf-8'))
    protocol = json.loads((out / 'protocol.json').read_text(encoding='utf-8'))
    groups = {v['video_id']: v['source_group'] for v in metrics['videos']}
    methods = [f'egemma_head_{v}_tcn' for v in VARIANTS] + BASELINES
    totals = {(r['method'], r['budget_per_min'], r['tolerance_s']): r for r in metrics['totals']}
    boot = {}
    for budget in ['2', '4', '8']:
        for tol in ['0.5', '1.0', '3.0', '5.0']:
            per_video = {m: {v['video_id']: tuple(v['metrics'][m][budget][tol][k] for k in ['found', 'candidates']) +
                                 (v['label_boundaries'], v['metrics'][m][budget][tol]['f1']) for v in metrics['videos']} for m in methods}
            boot[f'{budget}/{tol}'] = group_bootstrap(per_video, groups, args.reps, args.seed)
    dump(out / 'bootstrap_vs_pelt.json', dict(reference=REFERENCE, unit='Dataset source_group', groups=len(set(groups.values())),
                                             reps=args.reps, seed=args.seed, results=boot))
    # -91 observation metric A at -91's exact per-video frame counts (common_32 native PELT controls).
    controls = json.loads((EXP91 / 'runs/20261020_full41_comparison_v2/native_exact_frame_controls.json').read_text(encoding='utf-8'))
    orders = json.loads((out / 'frame_orders.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    gt = {vid: load_boundaries(samples[vid], 'starts') for vid in groups}
    short = {vid[7:]: vid for vid in groups}
    a_rows = []
    for i, ctl in enumerate(controls['native_dino_pelt_rbf']['common_32']):
        rate = ctl['candidate_budget_per_minute']
        counts = {short[p['id']]: p['selected_frames'] for p in ctl['per_video'] if p['id'] in short}
        ref_totals = {short[p['id']]: p['total'] for p in ctl['per_video'] if p['id'] in short}
        row = dict(rate=rate, unique_frames=sum(counts.values()),
                   references_match=all(ref_totals[v] == len(gt[v]) for v in counts),
                   # -91 per-video A restricted to this run's videos (equals the published macro for all 32).
                   prior={m: float(np.mean([p['rate'] for p in controls[m]['common_32'][i]['per_video'] if p['id'] in short])) for m in controls})
        for v in VARIANTS:
            rates, hits, total = [], 0, 0
            for vid, k in counts.items():
                h = boundary_hits(orders[v][vid][:k], gt[vid])
                rates.append(h.mean()); hits += int(h.sum()); total += len(h)
            row[f'egemma_head_{v}_tcn'] = dict(macro_video_A=float(np.mean(rates)), pooled_A=hits / total)
        a_rows.append(row)
    dump(out / 'observation_A_matched.json', a_rows)
    write_results(out, protocol, totals, boot, a_rows, methods, len(groups), sum(len(b) for b in gt.values()))


def write_results(out, protocol, totals, boot, a_rows, methods, n_videos, n_bounds):
    excluded = ''
    if protocol.get('exclude_annotators') or protocol.get('exclude_videos'):
        excluded = (f" Excluded from training and scoring: annotators {', '.join(protocol['exclude_annotators']) or '-'}; "
                    f"videos {', '.join(protocol['exclude_videos']) or '-'}.")
    L = [f'# Results: {out.name}', '',
         f'{n_videos} Dataset videos, {n_bounds} boundaries (starts).{excluded} OOF scores from 4 source-group folds (-91 assignment), '
         f'{len(protocol["seeds"])} seeds averaged. **All 32 videos were already used to develop and select s1bench methods; '
         'this is grouped cross-validation on development data, not a held-out test.**', '',
         '## Trainable parameters', '', '| Row | Input | Params |', '|---|---|---:|']
    dims = {'B': '768 raw', 'C': '16 TSM (±8)', 'D': '16 TSM + 3×768 Δ1/2/4', 'BC': '768 raw + 16 TSM'}
    for v in VARIANTS:
        L.append(f'| {v} | {dims[v]} | {protocol["trainable_parameters"][v]:,} |')
    for budget in ['2', '4', '8']:
        L += ['', f'## {budget} per minute: pooled F1 (macro F1)', '',
              '| Method | cands | ±0.5 s | ±1 s | ±3 s | ±5 s |', '|---|---:|---:|---:|---:|---:|']
        for m in methods:
            cells = [totals[(m, budget, t)] for t in [0.5, 1.0, 3.0, 5.0]]
            L.append(f'| {m} | {cells[0]["candidates"]} | ' + ' | '.join(f'{c["f1"]:.3f} ({c["macro_f1"]:.3f})' for c in cells) + ' |')
    L += ['', '## Difference from ptt_rbf_pelt_budget (group bootstrap 95% CI)', '',
          'Pooled F1 difference [CI]; macro F1 difference [CI]; per-video macro wins/losses.', '',
          '| Method | budget | tol | ΔF1 pooled | ΔF1 macro | W/L |', '|---|---:|---:|---|---|---|']
    for key, res in boot.items():
        budget, tol = key.split('/')
        for m in methods:
            if m == REFERENCE or m not in res:
                continue
            r = res[m]
            L.append(f'| {m} | {budget} | {tol} | {r["pooled_f1_diff"]:+.3f} [{r["pooled_ci"][0]:+.3f}, {r["pooled_ci"][1]:+.3f}] | '
                     f'{r["macro_f1_diff"]:+.3f} [{r["macro_ci"][0]:+.3f}, {r["macro_ci"][1]:+.3f}] | {r["video_wins"]}/{r["video_losses"]} |')
    L += ['', '## -91 observation metric A at -91 exact per-video frame counts (videos in this run, macro)', '',
          '| candidate cap/min | frames | native DINO PELT RBF | uniform pairs | -91 DINO fusion TCN | -91 vector TCN (MobileNet) | ' +
          ' | '.join(f'egemma {v}' for v in VARIANTS) + ' |', '|---:|---:|---:|---:|---:|---:|' + '---:|' * len(VARIANTS)]
    for r in a_rows:
        p = r['prior']
        L.append(f'| {r["rate"]} | {r["unique_frames"]} | {p["native_dino_pelt_rbf"]:.1%} | {p["uniform_pairs"]:.1%} | {p["dino_fusion_tcn"]:.1%} | '
                 f'{p["mobile_vector_tcn"]:.1%} | ' + ' | '.join(f'{r[f"egemma_head_{v}_tcn"]["macro_video_A"]:.1%}' for v in VARIANTS) + ' |')
    L += ['', 'References agree with -91 common_32 per-video totals: ' + str(all(r['references_match'] for r in a_rows)) + '.']
    (out / 'results.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('\n'.join(L))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('train'); t.add_argument('--run', required=True)
    t.add_argument('--exclude-annotators', nargs='*', default=[]); t.add_argument('--exclude-videos', nargs='*', default=[])
    t.add_argument('--steps', type=int, default=480); t.add_argument('--seeds', type=int, nargs='+', default=[104, 205])
    r = sub.add_parser('report'); r.add_argument('--run', required=True)
    r.add_argument('--reps', type=int, default=10000); r.add_argument('--seed', type=int, default=20261021)
    a = p.parse_args()
    train(a) if a.cmd == 'train' else report(a)
