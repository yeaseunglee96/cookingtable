"""InternVideo-Next vs EmbeddingGemma on the same 15 Dataset videos, same s1bench protocol.

    python extract.py --run 20261021_ivn_large_v1          (Robotable/.venv-gpu; features)
    python run.py candidates --run 20261021_ivn_large_v1    (computer_vision env; label-blind + OOF heads)
    (cd ../20261020_s1bench_unified && python -m s1bench evaluate --out <run dir> --tolerances 0.5,1,3,5)
    python run.py report --run 20261021_ivn_large_v1

Training-free rows on InternVideo-Next vectors (L2-normalised) use the unchanged s1bench code:
KTS (methods.kts_boundaries), RBF-PELT with per-budget penalty search (ptt.pelt_budget/rbf_costs,
min 2) and local similarity (methods._local_similarity). Learned rows reuse the B/C/D head and
training recipe of 20261021_nokey_egemma_learned_head/run.py unchanged (same -91 source-group
folds, soft targets, seeds, checkpoint rule); only the input vectors differ. Gemma rows on the
same videos are copied verbatim from the unified run and from 20261021_bcd_excl15_v1.
"""
import argparse
import csv
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HEAD_DIR = ROOT / 'experiments/boundary_detection/20261021_nokey_egemma_learned_head'
spec = importlib.util.spec_from_file_location('headrun', HEAD_DIR / 'run.py')
H = importlib.util.module_from_spec(spec); spec.loader.exec_module(H)  # also puts the repo s1bench on sys.path
sys.path.insert(0, str(ROOT.parent / 'Robotable/portable-transition-tests/experiments'))  # kit PELT solver
from s1bench import methods as M  # noqa: E402
from s1bench import ptt as P  # noqa: E402
from s1bench.dataset import load_boundaries, load_manifest  # noqa: E402

TAG = 'ivn_large_224_centred4s_1fps'
GEMMA_ROWS = ['uniform', 'ptt_rbf_pelt_budget', 'egemma_kts_1fps', 'egemma_local_similarity_1fps']
GEMMA_HEADS = HEAD_DIR / 'runs/20261021_bcd_excl15_v1/candidates'
REFERENCE = 'ptt_rbf_pelt_budget'


class Ctx:
    def __init__(self, counts):
        self.counts = counts


def norm(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def training_free(x, counts):
    times = np.arange(len(x), dtype=float)
    rbf = P.rbf_costs(x)
    return {
        'kts_1fps': {k: M.kts_boundaries(x, n) for k, n in counts.items()},
        'rbf_pelt_budget': {k: sorted(float(c) for c in P.pelt_budget(rbf, 2, n)[0]) for k, n in counts.items()},
        'local_similarity_1fps': M._local_similarity(Ctx(counts), x),
    }, times


def candidates(args):
    import torch
    out = HERE / 'runs' / args.run
    receipts = json.loads((out / 'receipts.json').read_text(encoding='utf-8'))
    (out / 'candidates').mkdir(exist_ok=True)
    items = []
    folds, group91 = H.fold_map()
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    for vid, rec in sorted(receipts.items()):
        assert H.sha(ROOT / rec['path']) == rec['sha256']
        with np.load(ROOT / rec['path']) as d:
            feats = {'centre': norm(d['centre'].astype(np.float64)), 'clip': norm(d['clip'].astype(np.float64))}
        base = json.loads((H.BASE_CANDIDATES / f'{vid}.json').read_text(encoding='utf-8'))
        counts = base['budget_counts']
        rec_out = dict(video_id=vid, oid=samples[vid].oid, duration_decoded_s=base['duration_decoded_s'], budget_counts=counts, methods={},
                       meta=dict(features=TAG, feature_sha256=rec['sha256'], gemma_rows_from=H.sha(H.BASE_CANDIDATES / f'{vid}.json')))
        for name, x in feats.items():
            rows, times = training_free(x, counts)
            for m, c in rows.items():
                rec_out['methods'][f'ivn_{name}_{m}'] = c
        for m in GEMMA_ROWS:
            rec_out['methods'][m] = base['methods'][m]
        heads = json.loads((GEMMA_HEADS / f'{vid}.json').read_text(encoding='utf-8'))['methods']
        for v in ['C', 'D']:
            rec_out['methods'][f'egemma_head_{v}_tcn'] = heads[f'egemma_head_{v}_tcn']
        items.append(dict(sample=samples[vid], id=vid, group=samples[vid].source_group, fold=folds[group91[samples[vid].oid.removeprefix('sha256:')]],
                          times=times, x=H.variant_inputs(feats['centre']), counts=counts, rec=rec_out))
    # Learned heads on InternVideo-Next centre vectors: identical recipe, folds and seeds.
    receipts_out = []
    for v in ['B', 'C', 'D']:
        ens = {it['id']: [] for it in items}
        for fold in range(4):
            test = [it for it in items if it['fold'] == fold]
            val = [it for it in items if it['fold'] == (fold + 1) % 4]
            tr = [it for it in items if it['fold'] not in (fold, (fold + 1) % 4)]
            if not test:
                continue
            H.attach_targets(tr + val)
            for seed in [104, 205]:
                model, mean, std, r = H.fit(tr, val, v, seed, 480)
                for vid, s in H.predict(model, test, v, mean, std).items():
                    ens[vid].append(s)
                r.update(variant=v, fold=fold, seed=seed, train_ids=[i['id'] for i in tr], validation_ids=[i['id'] for i in val],
                         test_ids=[i['id'] for i in test])
                receipts_out.append(r)
                print(json.dumps({k: r[k] for k in ['variant', 'fold', 'seed', 'best_validation_f1', 'trainable_parameters']}), flush=True)
                del model
                torch.cuda.empty_cache()
        for it in items:
            it['rec']['methods'][f'ivn_head_{v}_tcn'] = H.candidates_from(np.mean(ens[it['id']], axis=0), it)
    H.dump(out / 'head_training_receipts.json', receipts_out)
    for it in items:
        H.dump(out / 'candidates' / f"{it['id']}.json", it['rec'])
    H.dump(out / 'run_protocol.json', dict(code_sha256=H.sha(__file__), head_code_sha256=H.sha(HEAD_DIR / 'run.py'), videos=[it['id'] for it in items],
                                           folds={it['id']: it['fold'] for it in items}, paid_model_calls=0,
                                           labels_of_test_fold_read_during_prediction=False,
                                           evaluation_status='grouped CV on development data already used for method selection; not held-out'))
    print('candidates written', len(items))


def report(args):
    out = HERE / 'runs' / args.run
    metrics = json.loads((out / 'metrics_starts.json').read_text(encoding='utf-8'))
    groups = {v['video_id']: v['source_group'] for v in metrics['videos']}
    totals = {(r['method'], r['budget_per_min'], r['tolerance_s']): r for r in metrics['totals']}
    methods = sorted({r['method'] for r in metrics['totals']}, key=lambda m: -totals[(m, '4', 5.0)]['f1'])
    boot = {}
    for b in ['2', '4', '8']:
        for tol in ['1.0', '5.0']:
            pv = {m: {v['video_id']: tuple(v['metrics'][m][b][tol][k] for k in ['found', 'candidates']) + (v['label_boundaries'], v['metrics'][m][b][tol]['f1'])
                      for v in metrics['videos']} for m in methods}
            boot[f'{b}/{tol}'] = H.group_bootstrap(pv, groups, args.reps, 20261021)
    H.dump(out / 'bootstrap_vs_gemma_pelt.json', dict(reference=REFERENCE, reps=args.reps, results=boot))
    nb = sum(v['label_boundaries'] for v in metrics['videos'])
    L = [f'# InternVideo-Next vs EmbeddingGemma: {out.name}', '',
         f'{len(groups)} Dataset videos (annotators 장효준/박재현 and 필라프_3 excluded), {nb} boundaries (starts). '
         'Pooled F1 (macro F1 in brackets). Δ = pooled F1 minus Gemma RBF-PELT, source-group bootstrap 95% CI. '
         'All videos were used during development: grouped CV, not a held-out test.', '']
    for b in ['4', '2', '8']:
        L += [f'## {b} per minute', '', '| # | Method | cands | ±1 s | ±3 s | ±5 s | Δ ±1 s | Δ ±5 s |', '|---:|---|---:|---:|---:|---:|---|---|']
        for i, m in enumerate(sorted(methods, key=lambda m: -totals[(m, b, 5.0)]['f1']), 1):
            c = [totals[(m, b, t)] for t in [1.0, 3.0, 5.0]]
            d = [boot[f'{b}/{t}'].get(m) for t in ['1.0', '5.0']]
            ds = ['—' if x is None else f"{x['pooled_f1_diff']:+.3f} [{x['pooled_ci'][0]:+.3f}, {x['pooled_ci'][1]:+.3f}]" for x in d]
            L.append(f'| {i} | {m} | {c[0]["candidates"]} | ' + ' | '.join(f'{x["f1"]:.3f} ({x["macro_f1"]:.3f})' for x in c) + f' | {ds[0]} | {ds[1]} |')
        L.append('')
    (out / 'results.md').write_text('\n'.join(L), encoding='utf-8')
    print('\n'.join(L))


SHEETS = ROOT / 'experiments/boundary_detection/20261020_s1bench_unified/references/spreadsheet'


def sheet_boundaries(path):
    """Same rule as references/spreadsheet/NOTES.md and the learned-head spreadsheet.py: row starts after the first, dedup, >0."""
    with path.open(encoding='utf-8-sig', newline='') as f:
        starts = [float(r['start_s']) for r in csv.DictReader(f)]
    return sorted({round(s, 3) for s in starts[1:] if s > 0})


def spreadsheet(args):
    from s1bench.evaluate import match
    out = HERE / 'runs' / args.run
    with (SHEETS / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        sheets = {r['video_id']: r for r in csv.DictReader(f) if r['in_dataset'] == 'True'}
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    files = sorted((out / 'candidates').glob('*.json'))
    vids = [f.stem for f in files if f.stem in sheets]
    cands = {f.stem: json.loads(f.read_text(encoding='utf-8'))['methods'] for f in files if f.stem in sheets}
    refs = {v: {'spreadsheet': sheet_boundaries(SHEETS / sheets[v]['labels_csv']), 'dataset': load_boundaries(samples[v], 'starts')} for v in vids}
    groups = {v: samples[v].source_group for v in vids}
    methods = sorted(m for m in cands[vids[0]] if all(m in cands[v] and all(b in cands[v][m] for b in ['2', '4', '8']) for v in vids))  # budgeted lists only
    rows, pv = [], {}
    for ref in ['spreadsheet', 'dataset']:
        for m in methods:
            for b in ['2', '4', '8']:
                for tol in [0.5, 1.0, 3.0, 5.0]:
                    cells = []
                    for v in vids:
                        gt, c = refs[v][ref], cands[v][m][b]
                        found = match(gt, c, tol)['found']
                        p_, r_ = found / max(len(c), 1), found / max(len(gt), 1)
                        cells.append((found, len(c), len(gt), 2 * p_ * r_ / (p_ + r_) if p_ and r_ else 0.))
                        pv.setdefault((ref, b, tol), {}).setdefault(m, {})[v] = cells[-1]
                    f_, c_, l_ = (sum(x[i] for x in cells) for i in range(3))
                    p_, r_ = f_ / max(c_, 1), f_ / max(l_, 1)
                    rows.append(dict(reference=ref, method=m, budget_per_min=b, tolerance_s=tol, videos=len(vids), labels=l_, candidates=c_, found=f_,
                                     precision=round(p_, 4), recall=round(r_, 4), f1=round(2 * p_ * r_ / (p_ + r_) if p_ and r_ else 0., 4),
                                     macro_f1=round(float(np.mean([x[3] for x in cells])), 4)))
    with (out / 'summary_spreadsheet.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    boot = {f'{b}/{tol}': H.group_bootstrap(pv[('spreadsheet', b, tol)], groups, args.reps, 20261021) for b in ['2', '4', '8'] for tol in [1.0, 5.0]}
    H.dump(out / 'bootstrap_vs_gemma_pelt_spreadsheet.json', dict(reference=REFERENCE, reps=args.reps, videos=vids, results=boot))
    idx = {(r['reference'], r['method'], r['budget_per_min'], r['tolerance_s']): r for r in rows}
    ns, nd = (sum(len(refs[v][k]) for v in vids) for k in ['spreadsheet', 'dataset'])
    L = [f'# Spreadsheet-label scores: {out.name}', '',
         f'{len(vids)} videos that have both InternVideo-Next features and a spreadsheet sheet ({", ".join(sheets[v]["sheet"] for v in vids)}): '
         f'{ns} spreadsheet boundaries vs {nd} Dataset boundaries on the same videos. Labels: transcribed `references/spreadsheet/labels/*.csv` '
         '(row starts after the first). Learned heads were trained on Dataset labels (OOF). Pooled F1, spreadsheet (Dataset-label F1 in brackets); '
         'Δ = spreadsheet pooled F1 minus Gemma RBF-PELT, source-group bootstrap 95% CI. ±0.5 s is omitted: spreadsheet times are whole seconds. '
         'All videos were used during development: not a held-out test.', '']
    for b in ['4', '2', '8']:
        L += [f'## {b} per minute', '', '| # | Method | cands | ±1 s | ±3 s | ±5 s | Δ ±1 s | Δ ±5 s |', '|---:|---|---:|---:|---:|---:|---|---|']
        for i, m in enumerate(sorted(methods, key=lambda m: -idx[('spreadsheet', m, b, 5.0)]['f1']), 1):
            c = [idx[('spreadsheet', m, b, t)] for t in [1.0, 3.0, 5.0]]
            d = [idx[('dataset', m, b, t)]['f1'] for t in [1.0, 3.0, 5.0]]
            ds = ['—' if boot[f'{b}/{t}'].get(m) is None else '{:+.3f} [{:+.3f}, {:+.3f}]'.format(boot[f'{b}/{t}'][m]['pooled_f1_diff'], *boot[f'{b}/{t}'][m]['pooled_ci'])
                  for t in [1.0, 5.0]]
            L.append(f'| {i} | {m} | {c[0]["candidates"]} | ' + ' | '.join(f'{x["f1"]:.3f} ({y:.3f})' for x, y in zip(c, d)) + f' | {ds[0]} | {ds[1]} |')
        L.append('')
    (out / 'results_spreadsheet.md').write_text(chr(10).join(L), encoding='utf-8')
    print(chr(10).join(L))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('candidates'); c.add_argument('--run', required=True)
    r = sub.add_parser('report'); r.add_argument('--run', required=True); r.add_argument('--reps', type=int, default=10000)
    sp = sub.add_parser('spreadsheet'); sp.add_argument('--run', required=True); sp.add_argument('--reps', type=int, default=10000)
    a = p.parse_args()
    {'candidates': candidates, 'report': report, 'spreadsheet': spreadsheet}[a.cmd](a)
