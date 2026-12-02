"""Export every benchmark figure's data (results/viz/*.json) as tidy CSVs.

For each figure <name>.json this writes:
  <name>.points.csv   one row per mark: an answer timestamp, or a candidate of one method,
                      or an answer that method missed; with the matched partner and error
  <name>.summary.csv  one row per video × method × answer set: answers, candidates,
                      matched, precision, recall, F1 (and the highlighted band, if any)

Matches are recomputed with s1bench's one-to-one matcher at each requested tolerance
(default ±3 and ±5 s; a `tolerance_s` column tells them apart). The counts stored in the
JSON (drawn at ±5 s) are checked against the ±5 s recomputation. All figures use the
4-per-minute budget. Answer labels are copied for reading only; scoring uses times.

    python tools/export_figure_csv.py [--viz results/viz] [--out DIR] [--tols 3,5]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from s1bench.dataset import load_intervals, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402

DRAWN_TOL, BUDGET = 5.0, 4
REF_NAMES = {"dataset": "Dataset labels", "spreadsheet": "Spreadsheet answers"}


def catalog() -> dict:
    with (HERE / "report" / "method_catalog.csv").open(encoding="utf-8-sig", newline="") as f:
        return {r["method_id"]: r["name"] for r in csv.DictReader(f)}


def dataset_labels(samples, vid, times):
    iv = {round(s, 3): label for s, _, label in load_intervals(samples[vid])}
    return [iv.get(round(t, 3), "") for t in times]


def panels(name, fig, samples):
    """Yield (video_id, video_label, duration, refs{name: (times, labels)}, methods[(id, cands, stored)], extra)."""
    if name == "viz_egemma_kts_best_worst":
        for tag, v in fig.items():
            refs = {"dataset": (v["gt"], dataset_labels(samples, v["video_id"], v["gt"]))}
            yield (v["video_id"], f"{v['dish']} ({tag})", v["duration"], refs,
                   [("egemma_kts_1fps", v["cands"], {"dataset": len(v["pairs"])})], {})
    elif name == "viz_top10_shared_pair":
        ids = [m[0] for m in fig["methods"]]
        for v in fig["videos"]:
            refs = {"dataset": (v["gt"], dataset_labels(samples, v["id"], v["gt"]))}
            yield (v["id"], f"{v['dish']} ({v['tag']})", v["dur"], refs,
                   [(m, r["c"], {"dataset": r["tp"]}) for m, r in zip(ids, v["rows"])], {})
    elif name in ("viz_xlsx_top3_best_worst", "viz_xlsx_top5_best_worst"):
        ids = [m[0] for m in fig["methods"]]
        for v in fig["videos"]:
            refs = {"spreadsheet": (v["gt"], v["labels"])}
            yield (v["id"], f"{v['sheet']} ({v['tag']})", v["dur"], refs,
                   [(m, r["c"], {"spreadsheet": r["tp"]}) for m, r in zip(ids, v["rows"])], {})
    elif name.startswith("viz_xlsx_vs_egemma_kts"):
        for vid, v in fig.items():
            refs = {"spreadsheet": (v["gt"], v["labels"]), "dataset": (v["ds"], v["ds_labels"])}
            yield (vid, v["sheet"], v["dur"], refs,
                   [("egemma_kts_1fps", v["cands"], {"spreadsheet": len(v["pairs"]), "dataset": len(v["ds_pairs"])})], {})
    elif name == "viz_pasta3_top6":
        vid = fig["vid"] if fig["vid"].startswith("sha256-") else "sha256-" + fig["vid"]
        refs = {"spreadsheet": (fig["xa"], fig["xl"]), "dataset": (fig["ds"], fig["dlab"])}
        extra = {r["m"]: {"band_start_s": fig["band"][0], "band_end_s": fig["band"][1],
                          "band_caught": r["band_caught"], "band_cands": r["band_cands"]} for r in fig["rows"]}
        yield (vid, "토마토 파스타3", fig["dur"], refs,
               [(r["m"], r["c"], {"spreadsheet": len(r["hx"]), "dataset": len(r["hd"])}) for r in fig["rows"]], extra)
    else:
        raise ValueError(f"unknown figure layout: {name}")


def export(path: Path, samples, names, tols, out: Path) -> tuple[int, int, list]:
    name = path.stem
    fig = json.loads(path.read_text(encoding="utf-8"))
    points, summary, mismatches = [], [], []
    for vid, vlabel, dur, refs, methods, extra in panels(name, fig, samples):
      for TOL in tols:
        base = {"figure": name, "video_id": vid, "video": vlabel, "duration_s": round(float(dur), 3),
                "budget_per_min": BUDGET, "tolerance_s": TOL}
        if TOL == tols[0]:
          for ref, (times, labels) in refs.items():
            for t, lab in zip(times, labels):
                points.append({**base, "tolerance_s": "", "track": f"answer: {REF_NAMES[ref]}", "method_id": "",
                               "method": "", "reference": ref, "time_s": t, "status": "answer", "partner_s": "",
                               "error_s": "", "label": lab})
        for mid, cands, stored in methods:
            for ref, (times, labels) in refs.items():
                m = match(times, cands, TOL)
                if TOL == DRAWN_TOL and ref in stored and stored[ref] != m["found"]:
                    mismatches.append((name, vid, mid, ref, stored[ref], m["found"]))
                pair_c = {p["candidate_s"]: p for p in m["matches"]}
                lab = dict(zip(times, labels))
                for c in sorted(cands):
                    p = pair_c.get(c)
                    points.append({**base, "track": f"candidates vs {REF_NAMES[ref]}", "method_id": mid,
                                   "method": names.get(mid, mid), "reference": ref, "time_s": c,
                                   "status": "matched" if p else "unmatched",
                                   "partner_s": p["label_boundary_s"] if p else "",
                                   "error_s": round(p["candidate_s"] - p["label_boundary_s"], 3) if p else "",
                                   "label": lab.get(p["label_boundary_s"], "") if p else ""})
                for g in m["missed_s"]:
                    points.append({**base, "track": f"missed {REF_NAMES[ref]}", "method_id": mid,
                                   "method": names.get(mid, mid), "reference": ref, "time_s": g,
                                   "status": "missed", "partner_s": "", "error_s": "", "label": lab.get(g, "")})
                n, k, f = len(times), len(cands), m["found"]
                summary.append({**base, "method_id": mid, "method": names.get(mid, mid), "reference": ref,
                                "answers": n, "candidates": k, "matched": f,
                                "precision": round(f / k, 4) if k else "", "recall": round(f / n, 4) if n else "",
                                "f1": round(2 * f / (n + k), 4) if n + k else "",
                                **{c: extra.get(mid, {}).get(c, "") for c in
                                   ("band_start_s", "band_end_s", "band_caught", "band_cands")}})
    for suffix, rows in (("points", points), ("summary", summary)):
        with (out / f"{name}.{suffix}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return len(points), len(summary), mismatches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--viz", default=str(HERE / "results" / "viz"))
    ap.add_argument("--out", default="", help="output folder (default: next to the JSON)")
    ap.add_argument("--tols", default="3,5")
    a = ap.parse_args()
    tols = [float(t) for t in a.tols.split(",")]
    out = Path(a.out) if a.out else Path(a.viz)
    out.mkdir(parents=True, exist_ok=True)
    samples = {s.video_id: s for s in load_manifest()}
    names = catalog()
    bad = []
    for path in sorted(Path(a.viz).glob("viz_*.json")):
        n_points, n_summary, mismatches = export(path, samples, names, tols, out)
        bad += mismatches
        print(f"{path.stem}: {n_points} points, {n_summary} summary rows"
              + (f", {len(mismatches)} stored-count mismatches" if mismatches else ""))
    if bad:
        print("stored vs recomputed match counts differ:", bad)


if __name__ == "__main__":
    main()
