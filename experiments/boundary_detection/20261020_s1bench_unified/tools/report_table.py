"""Print one tolerance from s1bench summary CSVs as a markdown table.

    python tools/report_table.py results/full_all/summary_starts.csv --tol 5
"""
from __future__ import annotations

import argparse
import csv


def main():
    p = argparse.ArgumentParser()
    p.add_argument("summary")
    p.add_argument("--tol", type=float, default=5.0)
    p.add_argument("--budgets", default="2,4,8,preset,raw,dense")
    a = p.parse_args()
    rows = [r for r in csv.DictReader(open(a.summary, encoding="utf-8"))
            if float(r["tolerance_s"]) == a.tol]
    for b in a.budgets.split(","):
        group = sorted((r for r in rows if r["budget_per_min"] == b), key=lambda r: -float(r["f1"]))
        if not group:
            continue
        print(f"\n### budget {b}  (videos={group[0]['videos']}, labels={group[0]['labels']})\n")
        print("| # | method | cands | P | R | F1 | macro F1 |")
        print("|---|---|---|---|---|---|---|")
        for i, r in enumerate(group, 1):
            print(f"| {i} | {r['method']} | {r['candidates']} | {float(r['precision']):.3f} | "
                  f"{float(r['recall']):.3f} | **{float(r['f1']):.3f}** | {float(r['macro_f1']):.3f} |")


if __name__ == "__main__":
    main()
