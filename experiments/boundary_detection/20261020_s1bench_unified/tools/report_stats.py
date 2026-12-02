"""Numbers for the S1 behaviour report -> report/data/*.json|csv (no model calls, no new predictions).

Inputs: results/unified (candidates, summary), results/style (style_analysis.py output),
results/ablation_egemma_roi_bf16 (crop/bf16 EmbeddingGemma ablation), references/spreadsheet.

    python tools/report_stats.py
"""
from __future__ import annotations

import csv
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "tools"))
from s1bench.dataset import load_boundaries, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402
from style_analysis import answer_sets, nearest  # noqa: E402

OUT = HERE / "report" / "data"
FAMILIES = ["Baseline/control", "Pixel motion", "Colour/texture statistics", "CLIP embedding", "Gemma embedding"]
UNDER = {"egemma_grouping_1fps", "e109_pelt_lab_fixed_grid"}


def read_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p, rows):
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cat = {r["method_id"]: r for r in read_csv(HERE / "report/method_catalog.csv")}
    S = {s.video_id: s for s in load_manifest()}
    A = answer_sets()
    recs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "results/unified/candidates").glob("*.json"))}
    budgeted = sorted(m for m in next(iter(recs.values()))["methods"] if "4" in next(iter(recs.values()))["methods"][m])

    # 1. label density per video and groups
    dens = []
    for vid, v in A.items():
        d = len(v["dataset"]) / (v["dur"] / 60)
        grp = "coarse (<2.5/min)" if d < 2.5 else "medium (2.5-4/min)" if d < 4 else "fine (>=4/min)"
        dens.append({"video_id": vid, "dish": S[vid].dish, "annotator": "", "boundaries": len(v["dataset"]),
                     "minutes": round(v["dur"] / 60, 2), "per_min": round(d, 2), "group": grp,
                     "sheet_boundaries": len(v["sheet"]) if v["sheet"] else ""})
    man = {r["video_id"]: r for r in read_csv(S[next(iter(S))].annotation.parents[2] / "manifest.csv")}
    for r in dens:
        r["annotator"] = man[r["video_id"]]["annotator"]
    write_csv(OUT / "label_density.csv", dens)

    # 2. F1 tables: Dataset (32) from summary; spreadsheet (13 and 12 without 필라프3) recomputed from CSVs
    summ = read_csv(HERE / "results/unified/summary_starts.csv")
    pilaf3 = "sha256-e65db103d9c6"
    rank = []
    for m in budgeted:
        row = {"method_id": m, "name": cat[m]["name"], "features": cat[m]["features"], "segmenter": cat[m]["segmenter"]}
        for tol in ("3.0", "5.0"):
            r = next(x for x in summ if x["method"] == m and x["budget_per_min"] == "4" and x["tolerance_s"] == tol)
            row[f"ds_p@{tol[0]}"], row[f"ds_r@{tol[0]}"], row[f"ds_f1@{tol[0]}"] = r["precision"], r["recall"], r["f1"]
        for tag, keep in (("sh13", lambda v: True), ("sh12", lambda v: v != pilaf3)):
            f = n = c = 0
            for vid, rec in recs.items():
                if A[vid]["sheet"] and keep(vid):
                    ref = [t for t, _, _ in A[vid]["sheet"]]; cand = rec["methods"][m]["4"]
                    f += match(ref, cand, 5.0)["found"]; n += len(ref); c += len(cand)
            row[f"{tag}_p@5"], row[f"{tag}_r@5"], row[f"{tag}_f1@5"] = round(f / c, 4), round(f / n, 4), round(2 * f / (n + c), 4)
        rank.append(row)
    rank.sort(key=lambda r: -float(r["ds_f1@5"]))
    write_csv(OUT / "ranking_4min.csv", rank)

    # 3. catch@±3 overall per method (from style analysis) and per family
    cbe = read_csv(HERE / "results/style/catch_by_event.csv")
    catch = {(r["reference"], r["method"], r["group"]): float(r["rate"]) for r in cbe}

    # 4. Gemma segmenters, frame-diff variants, CLIP segmenters
    def block(ids):
        return [{"method_id": m, "name": cat[m]["name"], "segmenter": cat[m]["segmenter"],
                 "catch3_dataset": catch[("dataset", m, "all")], "catch3_sheet": catch[("sheet", m, "all")],
                 "ds_f1@5": next(float(r["ds_f1@5"]) for r in rank if r["method_id"] == m)} for m in ids]
    within = {
        "gemma": block([m for m in budgeted if cat[m]["features"] == "Gemma embedding"]),
        "clip": block([m for m in budgeted if cat[m]["features"] == "CLIP embedding"]),
        "frame_diff": block(["frame_difference_1fps", "frame_difference_4fps", "frame_difference_4fps_160",
                             "frame_difference_6fps_160", "frame_difference_4fps_refined", "multiscale_hybrid_4fps",
                             "optical_flow_4fps", "flowgebd_fn", "flowgebd_pt", "flowgebd_ensemble"]),
        "colour": block([m for m in budgeted if cat[m]["features"] == "Colour/texture statistics"]),
    }
    # crop/bf16 ablation for EmbeddingGemma
    abl = read_csv(HERE / "results/ablation_egemma_roi_bf16/summary_starts.csv")
    ab_rows = []
    for m in [m for m in budgeted if cat[m]["features"] == "Gemma embedding"]:
        a = [x for x in abl if x["method"] == m and x["budget_per_min"] == "4" and x["tolerance_s"] == "5.0"]
        if a:
            ab_rows.append({"method_id": m, "name": cat[m]["name"], "crop_bf16_f1@5": float(a[0]["f1"]),
                            "full_fp32_f1@5": next(float(r["ds_f1@5"]) for r in rank if r["method_id"] == m)})
    within["gemma_input_ablation"] = ab_rows
    (OUT / "within_family.json").write_text(json.dumps(within, ensure_ascii=False, indent=1), encoding="utf-8")

    # 5. timing: signed offset of nearest candidate for caught events (±3 s), per family, both answer sets
    timing = []
    for fam in FAMILIES:
        ms = [m for m in budgeted if cat[m]["features"] == fam and m not in UNDER]
        for ref in ("dataset", "sheet"):
            offs = []
            for m in ms:
                for vid, rec in recs.items():
                    ev = A[vid][ref]
                    if not ev:
                        continue
                    c = rec["methods"][m]["4"]
                    for t, _, _ in ev:
                        if c:
                            u = min(c, key=lambda x: abs(x - t))
                            if abs(u - t) <= 3:
                                offs.append(u - t)
            timing.append({"family": fam, "reference": ref, "caught": len(offs),
                           "median_signed_s": round(st.median(offs), 2), "median_abs_s": round(st.median(map(abs, offs)), 2),
                           "within_1s": round(sum(abs(o) <= 1 for o in offs) / len(offs), 3)})
    write_csv(OUT / "timing_by_family.csv", timing)

    # 6. far candidates per family (mean of member shares)
    far = read_csv(HERE / "results/style/far_candidates.csv")
    fam_far = []
    for fam in FAMILIES:
        ms = [m for m in budgeted if cat[m]["features"] == fam and m not in UNDER]
        tot_far = tot = 0
        where = Counter()
        seen = set()
        for r in far:
            if r["method"] in ms:
                where[r["where"]] += int(r["count"])
                if r["method"] not in seen:
                    seen.add(r["method"]); tot_far += int(r["far"]); tot += int(r["candidates"])
        row = {"family": fam, "far_share": round(tot_far / tot, 3) if tot else 0}
        for k in ["during add solid", "during add liquid", "during add seasoning", "during stir/mix", "during flip/shake",
                  "during leave to cook", "during heat/prep", "during serve/clear", "during other"]:
            row[k] = round(where[k] / tot_far, 3) if tot_far else 0
        row["(first 20 s)"] = round(where["(first 20 s)"] / tot_far, 3) if tot_far else 0
        row["(last 20 s)"] = round(where["(last 20 s)"] / tot_far, 3) if tot_far else 0
        fam_far.append(row)
    write_csv(OUT / "far_by_family.csv", fam_far)

    # 7. density-group performance for representative methods (Dataset, F1@5, 4/min)
    reps = ["egemma_kts_1fps", "clip_kts_1fps", "e109_hsv_tw5", "frame_difference_4fps", "uniform"]
    grp_of = {r["video_id"]: r["group"] for r in dens}
    dg = []
    for m in reps:
        agg = defaultdict(lambda: [0, 0, 0])
        for vid, rec in recs.items():
            ref = load_boundaries(S[vid]); c = rec["methods"][m]["4"]
            a = agg[grp_of[vid]]; a[0] += match(ref, c, 5.0)["found"]; a[1] += len(ref); a[2] += len(c)
        for g, (f, n, c) in sorted(agg.items()):
            dg.append({"method_id": m, "name": cat[m]["name"], "group": g, "videos": sum(1 for v in grp_of.values() if v == g),
                       "precision": round(f / c, 3), "recall": round(f / n, 3), "f1": round(2 * f / (n + c), 3)})
    write_csv(OUT / "density_groups.csv", dg)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
