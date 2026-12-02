"""S15P31E109-379: EPIC-KITCHENS-100 label and extraction statistics for the S1 future-plan report.

    python -X utf8 research/decisions/20261102_s1_cascade_speedup_plan_analysis/ek100_label_stats.py --root C:/Users/SSAFY/data/epic-kitchens/ivn_hist_v1

Reads only the local EK100 share output (`labels/*.csv`, `receipts.jsonl`) and prints summary numbers.
EK100 is CC BY-NC 4.0: no video, feature or derived label is written; only aggregate counts are printed.

Coarsening rules (boundaries per minute are compared with our human labels, 3.9-5.7 per minute):
  R0  every action start
  R1  per 1 s bin, the action covering most of the bin; boundary when it changes
  Rk  as R1 keyed by noun class (or verb+noun class), background bins take the previous label, then any run
      shorter than m s is merged into its longer neighbour ("absorbed"); boundary = start of each run
"""
import argparse
import csv
import json
import statistics as st
from pathlib import Path


def ts(x):
    h, m, s = x.split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def per_second(rows, dur, key):
    n = int(dur) + 1
    lab = [None] * n
    for r in rows:
        a, b, k = ts(r['start_timestamp']), ts(r['stop_timestamp']), key(r)
        for t in range(int(a), min(n, int(b) + 1)):
            cov = min(b, t + 1) - max(a, t)
            if cov > 0 and (lab[t] is None or cov > lab[t][0]):
                lab[t] = (cov, k)
    return [x[1] if x else None for x in lab]


def fill(seq):
    out, last = [], None
    for x in seq:
        last = x if x is not None else last
        out.append(last)
    return out


def runs(seq):
    out = []
    for t, x in enumerate(seq):
        if out and out[-1][0] == x:
            out[-1][2] = t + 1
        else:
            out.append([x, t, t + 1])
    return out


def absorb(seq, m):
    """merge runs shorter than m s into the longer neighbour until none remain; return run starts"""
    r = runs(seq)
    while len(r) > 1:
        short = [i for i, (_, a, b) in enumerate(r) if b - a < m]
        if not short:
            break
        i = short[0]
        left = r[i - 1][2] - r[i - 1][1] if i > 0 else -1
        right = r[i + 1][2] - r[i + 1][1] if i + 1 < len(r) else -1
        j = i + 1 if right > left else i - 1
        r[j][1], r[j][2] = min(r[j][1], r[i][1]), max(r[j][2], r[i][2])
        del r[i]
        k = 0
        while k + 1 < len(r):
            if r[k][0] == r[k + 1][0]:
                r[k][2] = r[k + 1][2]
                del r[k + 1]
            else:
                k += 1
    return [a for _, a, _ in r][1:]


def main(root):
    receipts = [json.loads(l) for l in (root / 'receipts.jsonl').open(encoding='utf-8')]
    dur = {r['video_id']: r['seconds'] for r in receipts}
    sec = sum(r['seconds'] for r in receipts)
    ext = sum(r['extract_seconds'] for r in receipts)
    rates = [r['extract_seconds'] / r['seconds'] for r in receipts if r['seconds'] >= 120]
    q = st.quantiles(rates, n=10)
    print(f"videos {len(receipts)}  hours {sec / 3600:.1f}  participants {len({v.split('_')[0] for v in dur})}")
    print(f"IVN+HSV extraction: mean {ext / sec:.3f} s per video-s ({60 * ext / sec:.1f} s per video-min); "
          f"per video >=2 min median {st.median(rates):.3f} (p10 {q[0]:.3f}, p90 {q[-1]:.3f}, n {len(rates)}); "
          f"download {sum(r.get('download_seconds') or 0 for r in receipts) / 3600:.1f} h")

    videos = {}
    for p in sorted((root / 'labels').glob('*.csv')):
        rows = list(csv.DictReader(p.open(encoding='utf-8')))
        if rows and p.stem in dur:
            videos[p.stem] = rows
    split = {}
    for v, rows in videos.items():
        split[rows[0]['split']] = split.get(rows[0]['split'], 0) + 1
    all_rows = [r for rows in videos.values() for r in rows]
    lengths = [ts(r['stop_timestamp']) - ts(r['start_timestamp']) for r in all_rows]
    overlap = 0
    for rows in videos.values():
        iv = sorted((ts(r['start_timestamp']), ts(r['stop_timestamp'])) for r in rows)
        overlap += sum(1 for i in range(1, len(iv)) if iv[i][0] < iv[i - 1][1])
    print(f"splits {split}  segments {len(all_rows)}  median length {st.median(lengths):.2f} s  "
          f"start before previous ends {overlap} ({overlap / len(all_rows):.1%})")

    rules = {'R0 every action start': None, 'R1 dominant action per second': None}
    for name, key in [('noun', lambda r: r['noun_class']), ('verb+noun', lambda r: (r['verb_class'], r['noun_class']))]:
        for m in (1, 3, 5, 8):
            rules[f'{name} change, runs < {m} s absorbed'] = (key, m)
    count = dict.fromkeys(rules, 0)
    segs = {k: [] for k in rules}
    minutes = 0.0
    labelled = [v for v, rows in videos.items() if rows[0]['split'] != 'test']  # test rows carry no verb/noun
    for v in labelled:
        rows, d = videos[v], dur[v]
        minutes += d / 60
        for name, spec in rules.items():
            if name.startswith('R0'):
                b = sorted(ts(r['start_timestamp']) for r in rows)[1:]
            elif name.startswith('R1'):
                s = per_second(rows, d, lambda r: (r['verb'], r['noun']))
                b = [t for t in range(1, len(s)) if s[t] != s[t - 1]]
            else:
                b = absorb(fill(per_second(rows, d, spec[0])), spec[1])
            count[name] += len(b)
            edges = [0] + sorted(b) + [d]
            segs[name] += [y - x for x, y in zip(edges, edges[1:])]
    print(f"labelled (train+validation) videos {len(labelled)}, minutes {minutes:.0f}")
    for name in rules:
        print(f"  {name:36s} {count[name] / minutes:5.1f} per min   median segment {st.median(segs[name]):5.1f} s")


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True, help='EK100 share output folder (ivn_hist_v1)')
    main(p.parse_args().root)
