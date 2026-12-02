"""Score every candidate list against the spreadsheet answer labels (references/spreadsheet).

    python spreadsheet.py --run 20261021_spreadsheet_v1

Spreadsheet boundaries follow references/spreadsheet/NOTES.md: start of every row after the first,
deduplicated, 0 s excluded, read from the transcribed labels/*.csv (includes the 리조또3 correction).
The same videos are also scored against their Dataset labels so the two references can be compared.
Candidates: all methods in the unified s1bench run, plus the learned heads (OOF) from this folder.
"""
import argparse
import csv
import json

import numpy as np

from run import BASE_CANDIDATES, HERE, ROOT, UNIFIED, dump, group_bootstrap, sha
from s1bench.dataset import load_boundaries, load_manifest
from s1bench.evaluate import match

SHEETS = UNIFIED / 'references/spreadsheet'
HEAD_RUNS = {'': '20261021_bcd_v1', '_excl15': '20261021_bcd_excl15_v1'}
EXCLUDED_ANNOTATORS = {'장효준', '박재현'}
EXCLUDED_VIDEOS = {'sha256-e65db103d9c6'}
TOLS = [0.5, 1.0, 3.0, 5.0]
REFERENCE = 'ptt_rbf_pelt_budget'


def sheet_boundaries(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        starts = [float(r['start_s']) for r in csv.DictReader(f)]
    return sorted({round(s, 3) for s in starts[1:] if s > 0})


def prf(found, labels, cands):
    p = found / cands if cands else 0.
    r = found / labels if labels else 0.
    return p, r, (2 * p * r / (p + r) if p and r else 0.)


def main(args):
    out = HERE / 'runs' / args.run
    if out.exists():
        raise SystemExit('run exists: ' + str(out))
    out.mkdir(parents=True)
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    with (ROOT / 'Dataset/manifest.csv').open(encoding='utf-8', newline='') as f:
        annotator = {r['video_id']: r['annotator'] for r in csv.DictReader(f)}
    with (SHEETS / 'manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        sheets = [r for r in csv.DictReader(f) if r['in_dataset'] == 'True']
    videos = {}
    for r in sheets:
        vid = r['video_id']
        cands = json.loads((BASE_CANDIDATES / f'{vid}.json').read_text(encoding='utf-8'))['methods']
        for suffix, run in HEAD_RUNS.items():
            p = HERE / 'runs' / run / 'candidates' / f'{vid}.json'
            if p.exists():
                heads = json.loads(p.read_text(encoding='utf-8'))['methods']
                cands.update({k + suffix: v for k, v in heads.items() if k.startswith('egemma_head_')})
        videos[vid] = dict(sheet=r['sheet'], group=samples[vid].source_group, annotator=annotator[vid],
                           excluded=annotator[vid] in EXCLUDED_ANNOTATORS or vid in EXCLUDED_VIDEOS,
                           refs={'spreadsheet': sheet_boundaries(SHEETS / r['labels_csv']), 'dataset': load_boundaries(samples[vid], 'starts')},
                           labels_sha256=sha(SHEETS / r['labels_csv']), cands=cands)
    # A method/budget is scored on a cohort only if every video in it has that list.
    cohorts = {'all13': sorted(videos), 'excl10': sorted(v for v in videos if not videos[v]['excluded'])}
    rows, per_video, boot = [], {}, {}
    for cname, vids in cohorts.items():
        keys = set.intersection(*[{(m, b) for m, bs in videos[v]['cands'].items() for b in bs} for v in vids])
        for ref in ['spreadsheet', 'dataset']:
            for m, b in sorted(keys):
                for tol in TOLS:
                    cells = []
                    for v in vids:
                        gt, c = videos[v]['refs'][ref], videos[v]['cands'][m][b]
                        found = match(gt, c, tol)['found']
                        cells.append((v, found, len(c), len(gt), prf(found, len(gt), len(c))[2]))
                        per_video.setdefault(f'{cname}|{ref}|{b}|{tol}', {}).setdefault(m, {})[v] = cells[-1][1:]
                    f_, c_, l_ = (sum(x[i] for x in cells) for i in (1, 2, 3))
                    p, r, f1 = prf(f_, l_, c_)
                    rows.append(dict(cohort=cname, reference=ref, method=m, budget_per_min=b, tolerance_s=tol, videos=len(vids),
                                     labels=l_, candidates=c_, found=f_, precision=round(p, 4), recall=round(r, 4), f1=round(f1, 4),
                                     macro_f1=round(float(np.mean([x[4] for x in cells])), 4)))
        for b in ['2', '4', '8']:
            for tol in [1.0, 5.0]:
                key = f'{cname}|spreadsheet|{b}|{tol}'
                pv = {m: d for m, d in per_video[key].items() if REFERENCE in per_video[key] and len(d) == len(vids)}
                boot[key] = group_bootstrap(pv, {v: videos[v]['group'] for v in vids}, args.reps, args.seed)
    with (out / 'summary_spreadsheet.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    dump(out / 'bootstrap_vs_pelt_spreadsheet.json', dict(reference=REFERENCE, unit='Dataset source_group', reps=args.reps, seed=args.seed, results=boot))
    dump(out / 'protocol.json', dict(code_sha256=sha(__file__), spreadsheet_manifest_sha256=sha(SHEETS / 'manifest.csv'),
                                     head_runs=HEAD_RUNS, cohorts=cohorts, excluded_annotators=sorted(EXCLUDED_ANNOTATORS),
                                     excluded_videos=sorted(EXCLUDED_VIDEOS), paid_model_calls=0,
                                     videos={v: {k: d[k] for k in ['sheet', 'group', 'annotator', 'excluded', 'labels_sha256']} |
                                             {'spreadsheet_boundaries': len(d['refs']['spreadsheet']), 'dataset_boundaries': len(d['refs']['dataset'])}
                                             for v, d in videos.items()}))
    write_md(out, rows, boot, cohorts, videos)


def write_md(out, rows, boot, cohorts, videos):
    idx = {(r['cohort'], r['reference'], r['method'], r['budget_per_min'], r['tolerance_s']): r for r in rows}
    sp = sum(len(d['refs']['spreadsheet']) for d in videos.values()); ds = sum(len(d['refs']['dataset']) for d in videos.values())
    L = [f'# Spreadsheet-label benchmark: {out.name}', '',
         f'{len(videos)} spreadsheet sheets that map to Dataset videos: {sp} spreadsheet boundaries vs {ds} Dataset boundaries on the same videos. '
         f'`excl10` drops annotators 장효준/박재현 and 필라프_3. Learned heads are OOF scores trained on **Dataset** labels '
         '(the `_excl15` heads were trained without the excluded videos). No held-out test: all of these videos were used during development.', '']
    for cname in cohorts:
        for b in ['4', '2', '8']:
            ms = sorted({m for (c, ref, m, bb, t) in idx if c == cname and ref == 'spreadsheet' and bb == b},
                        key=lambda m: -idx[(cname, 'spreadsheet', m, b, 5.0)]['f1'])
            L += [f'## {cname}, {b} per minute: spreadsheet pooled F1 (Dataset-label F1 on the same videos)', '',
                  '| # | Method | cands | ±0.5 s | ±1 s | ±3 s | ±5 s | ΔF1 vs PELT ±5 s [95% CI] |', '|---:|---|---:|---:|---:|---:|---:|---|']
            for i, m in enumerate(ms, 1):
                cells = [idx[(cname, 'spreadsheet', m, b, t)] for t in TOLS]
                dsf = [idx[(cname, 'dataset', m, b, t)]['f1'] for t in TOLS]
                bt = boot[f'{cname}|spreadsheet|{b}|5.0'].get(m)
                ci = f'{bt["pooled_f1_diff"]:+.3f} [{bt["pooled_ci"][0]:+.3f}, {bt["pooled_ci"][1]:+.3f}]' if bt else '—'
                L.append(f'| {i} | {m} | {cells[0]["candidates"]} | ' + ' | '.join(f'{c["f1"]:.3f} ({d:.3f})' for c, d in zip(cells, dsf)) + f' | {ci} |')
            L.append('')
        other = sorted({bb for (c, ref, m, bb, t) in idx if c == cname and bb not in ('2', '4', '8')})
        if other:
            L += [f'## {cname}, unbudgeted lists ({", ".join(other)}): spreadsheet F1 ±1 / ±5 s', '', '| Method | key | cands | P/R/F1 ±1 s | P/R/F1 ±5 s |', '|---|---|---:|---|---|']
            for (c, ref, m, bb, t), r in sorted(idx.items()):
                if c == cname and ref == 'spreadsheet' and bb in other and t == 1.0:
                    r5 = idx[(c, ref, m, bb, 5.0)]
                    L.append(f'| {m} | {bb} | {r["candidates"]} | {r["precision"]:.2f}/{r["recall"]:.2f}/{r["f1"]:.3f} | {r5["precision"]:.2f}/{r5["recall"]:.2f}/{r5["f1"]:.3f} |')
            L.append('')
    (out / 'results.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('\n'.join(L[:60]))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run', required=True); p.add_argument('--reps', type=int, default=10000); p.add_argument('--seed', type=int, default=20261021)
    main(p.parse_args())
