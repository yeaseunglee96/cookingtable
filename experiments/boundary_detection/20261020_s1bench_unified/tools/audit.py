"""Integrity audit of an s1bench results folder against Dataset and the weekend run.py run.

Checks (no labels are used for any prediction; this only inspects stored outputs):
  A  every candidate list: sorted, no duplicates, finite, inside [0, duration], count vs budget k
  B  method coverage per video
  C  ground truth: totals and starts-distinct vs run.py protocol references
  D  matcher + e109 import: rebuild run.py's own 3/min candidates and compare TP with its CSV
  E  feature caches: frame counts; KTS recomputed from cached CLIP/EmbeddingGemma vs stored
  F  decode duration vs manifest; first-interval offsets excluded by the 'starts' rule
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from s1bench.dataset import DEFAULT_REPO, load_boundaries, load_intervals, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402
from s1bench.methods import kts_boundaries  # noqa: E402
sys.path.insert(0, str(HERE / "tools"))
from import_e109_candidates import load_rankings  # noqa: E402

UNDER_BUDGET_BY_DESIGN = {"egemma_grouping_1fps", "egemma_tree_1fps", "e109_pelt_lab_fixed_grid"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "results/full_all"))
    ap.add_argument("--e109-run", default=str(DEFAULT_REPO / "experiments/boundary_detection/"
                                               "20261016_S15P31E109-31_weekend/runs/20261019_dataset32_kojh"))
    ap.add_argument("--egemma-cache", default="egemma2_280tok_roi_1fps",
                    help="feature cache tag used by the egemma_*/ptt_* methods in this results folder")
    a = ap.parse_args()
    out, e109 = Path(a.out), Path(a.e109_run)
    samples = {s.video_id: s for s in load_manifest()}
    recs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((out / "candidates").glob("*.json"))}
    problems = collections.Counter()
    notes = collections.defaultdict(list)

    # A/B -------------------------------------------------------------------
    all_methods = sorted({m for r in recs.values() for m in r["methods"]})
    print(f"A/B: {len(recs)} candidate files, {len(all_methods)} methods")
    for vid, r in recs.items():
        dur = r["duration_decoded_s"]
        for m in all_methods:
            if m not in r["methods"]:
                if not m.startswith("e109_"):
                    problems["missing_method"] += 1
                    notes["missing_method"].append((vid, m))
                continue
            for b, c in r["methods"][m].items():
                arr = np.asarray(c, float)
                if len(arr) and not np.all(np.isfinite(arr)):
                    problems["nonfinite"] += 1
                if list(arr) != sorted(arr):
                    problems["unsorted"] += 1; notes["unsorted"].append((vid, m, b))
                if len(set(np.round(arr, 3))) != len(arr):
                    problems["duplicates"] += 1; notes["duplicates"].append((vid, m, b))
                if len(arr) and (arr.min() < 0 or arr.max() > dur + 1e-6):
                    problems["out_of_range"] += 1; notes["out_of_range"].append((vid, m, b, arr.min(), arr.max(), dur))
                if b in r["budget_counts"]:
                    k = r["budget_counts"][b]
                    if len(arr) > k:
                        notes["over_budget"].append((m, b, vid, len(arr), k))
                    elif len(arr) < k and m not in UNDER_BUDGET_BY_DESIGN:
                        notes["under_budget"].append((m, b, vid, len(arr), k))
        e109_n = sum(m.startswith("e109_") for m in r["methods"])
        if e109_n not in (0, 21):
            problems["e109_partial"] += 1
    for key in ("over_budget", "under_budget"):
        by = collections.Counter((m, b) for m, b, *_ in notes[key])
        print(f"  {key}: {sum(by.values())} lists" + "".join(f"\n    {m} @{b}: {n} videos" for (m, b), n in sorted(by.items())))
    e109_videos = [v for v, r in recs.items() if any(m.startswith("e109_") for m in r["methods"])]
    print(f"  e109 methods present on {len(e109_videos)} videos")

    # C ---------------------------------------------------------------------
    total = sum(len(load_boundaries(samples[v], "starts")) for v in recs)
    seg_total = sum(len(load_intervals(samples[v])) for v in recs)
    print(f"C: starts boundaries {total} (= segments {seg_total} - videos {len(recs)} -> {seg_total - len(recs)})")
    if total != seg_total - len(recs):
        notes["gt_note"].append("starts total differs from segments-minus-videos (duplicate start times?)")
    proto = json.loads((e109 / "protocol.json").read_text(encoding="utf-8"))
    gt_mismatch = 0
    for item in proto["inputs"]:
        vid = "sha256-" + item["id"]
        mine = load_boundaries(samples[vid], "starts-distinct")
        theirs = sorted(round(b["time_s"], 3) for b in item["boundaries"])
        if mine != theirs:
            gt_mismatch += 1; notes["gt_mismatch"].append((vid, len(mine), len(theirs)))
    print(f"  starts-distinct vs run.py references: {len(proto['inputs']) - gt_mismatch}/{len(proto['inputs'])} videos identical")
    problems["gt_mismatch"] += gt_mismatch

    # D ---------------------------------------------------------------------
    theirs = {}
    with (e109 / "candidate_scores.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            theirs[(row["video_id"], row["method"], float(row["tol_s"]))] = int(row["tp"])
    rankings = load_rankings(e109)
    checked = diff = 0
    for item in proto["inputs"]:
        refs = [b["time_s"] for b in item["boundaries"]]
        k = math.ceil(item["duration_s"] / 60 * 3)
        for method, order in rankings[item["id"]].items():
            cand = (np.linspace(0, item["duration_s"], k + 2)[1:-1] if method == "uniform"
                    else np.asarray(order[:k], int) / 2.0)
            for tol in (1.0, 2.0, 5.0):
                checked += 1
                if match(refs, list(cand), tol)["found"] != theirs[(item["id"], method, tol)]:
                    diff += 1; notes["matcher_diff"].append((item["id"], method, tol))
    print(f"D: run.py 3/min candidates re-scored with s1bench matcher: {checked - diff}/{checked} TP identical")
    problems["matcher_diff"] += diff
    imp_bad = 0
    for item in proto["inputs"]:
        r = recs["sha256-" + item["id"]]
        for method, order in rankings[item["id"]].items():
            if method == "uniform":
                continue
            for b, k in r["budget_counts"].items():
                if r["methods"][f"e109_{method}"][b] != sorted(round(i / 2.0, 3) for i in order[:k]):
                    imp_bad += 1
    print(f"  e109 import vs run.py rankings: {imp_bad} mismatching lists")
    problems["import_mismatch"] += imp_bad

    # E ---------------------------------------------------------------------
    cache = HERE / "cache"
    kts_bad = collections.Counter()
    for vid, r in recs.items():
        n_expected = math.ceil(round(r["duration_decoded_s"] * 4) / 4)
        for name, method in ((a.egemma_cache, "egemma_kts_1fps"), ("clip_vitb32_roi_1fps", "clip_kts_1fps")):
            path = cache / f"{vid}.{name}.npz"
            if not path.exists():
                problems[f"missing_cache_{name}"] += 1
                continue
            with np.load(path, allow_pickle=False) as d:
                x = d["frames"].astype(np.float64)
            if len(x) != n_expected:
                problems["cache_length"] += 1; notes["cache_length"].append((vid, name, len(x), n_expected))
            norms = np.linalg.norm(x, axis=1)
            if not np.allclose(norms, 1, atol=1e-2):
                notes["cache_norm"].append((vid, name, float(norms.min()), float(norms.max())))
            for b, k in r["budget_counts"].items():
                if kts_boundaries(x, k) != r["methods"][method][b]:
                    kts_bad[method] += 1
                    notes["kts_recompute"].append((vid, method, b))
    print(f"E: KTS recomputed from cached features != stored: {dict(kts_bad) or 'none'}")
    tok = set()
    for p in cache.glob(f"*.{a.egemma_cache}.npz"):
        with np.load(p, allow_pickle=False) as d:
            tok.add((int(d["vision_token_cap"]), str(d["revision"]), str(d["dtype"]),
                     str(d["input"]) if "input" in d.files else "roi"))
    tags = collections.Counter(r.get("meta", {}).get("egemma_features", "unrecorded") for r in recs.values())
    print(f"  egemma feature tag recorded in candidate files: {dict(tags)}")
    print(f"  EmbeddingGemma cache settings: {tok}")
    pen_missing = [(v, m) for v, r in recs.items() for m in r["methods"]
                   if m.endswith("pelt_budget") and f"{m}_penalties" not in r.get("meta", {})]
    print(f"  PELT budget penalties recorded: {'all' if not pen_missing else pen_missing}")

    # F ---------------------------------------------------------------------
    worst = max(abs(r["duration_decoded_s"] - samples[v].duration_s) for v, r in recs.items())
    print(f"F: max |decoded - manifest duration| = {worst:.3f} s")
    offsets = [(v, sorted(load_intervals(samples[v]))[0][0]) for v in recs]
    late = [(v, s) for v, s in offsets if s > 0.5]
    print(f"  videos whose first labeled interval starts after 0.5 s (start not counted by 'starts'): {len(late)} {late}")

    print("\nPROBLEMS:", dict(problems) or "none")
    for key in ("missing_method", "unsorted", "duplicates", "out_of_range", "gt_mismatch", "matcher_diff",
                "cache_length", "cache_norm", "kts_recompute", "gt_note"):
        if notes.get(key):
            print(f"  {key}: {notes[key][:8]}{' ...' if len(notes[key]) > 8 else ''}")


if __name__ == "__main__":
    main()
