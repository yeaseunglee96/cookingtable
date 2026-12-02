"""Build the tidy CSV layer (data/) from the benchmark outputs.

Every table carries readable method names and families from report/method_catalog.csv.
Scores cover ±3 and ±5 s (the main benchmark also keeps ±0.5 and ±1 s). Nothing here
re-runs a detector: everything is read from saved candidates and score files, except the
spreadsheet tables, which re-score the saved candidates against references/spreadsheet/.

    python tools/export_clean_data.py [--out results/clean_data]
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from s1bench.dataset import load_boundaries, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402

RES = HERE / "results"
TOLS = (3.0, 5.0)
BUDGETS = ("2", "4", "8")


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def prf(found, refs, cands):
    p = found / cands if cands else 0.0
    r = found / refs if refs else 0.0
    f = 2 * found / (refs + cands) if refs + cands else 0.0
    return round(p, 4), round(r, 4), round(f, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(RES / "clean_data"))
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    cat = {r["method_id"]: r for r in read_csv(HERE / "report" / "method_catalog.csv")}

    def mcols(mid):
        r = cat[mid]
        return {"method_id": mid, "method": r["name"], "features": r["features"], "segmenter": r["segmenter"]}

    counts = {}
    shutil.copyfile(HERE / "report" / "method_catalog.csv", out / "methods.csv")
    counts["methods.csv"] = len(cat)

    # videos ---------------------------------------------------------------
    samples = {s.video_id: s for s in load_manifest()}
    manifest = {r["video_id"]: r for r in read_csv(samples[next(iter(samples))].annotation.parents[2] / "manifest.csv")}
    style = json.loads((RES / "unified" / "style_assignment.json").read_text(encoding="utf-8"))
    sheets = {r["video_id"]: r for r in read_csv(HERE / "references/spreadsheet/manifest.csv") if r["video_id"]}

    def sheet_bounds(vid):
        rows = read_csv(HERE / "references/spreadsheet" / sheets[vid]["labels_csv"])
        starts = [float(r["start_s"]) for r in rows]
        return sorted({x for x in starts[1:] if x > 0})

    videos = []
    for vid, s in samples.items():
        nb = len(load_boundaries(s))
        videos.append({"video_id": vid, "oid": s.oid, "dish": s.dish, "annotator": manifest[vid]["annotator"],
                       "duration_s": round(s.duration_s, 3), "width": s.width, "height": s.height,
                       "orientation": "portrait" if s.portrait else "landscape",
                       "boundaries": nb, "boundaries_per_min": round(nb / s.duration_s * 60, 2),
                       "density_group": style[vid[7:]][0],
                       "spreadsheet_sheet": sheets.get(vid, {}).get("sheet", ""),
                       "spreadsheet_boundaries": len(sheet_bounds(vid)) if vid in sheets else ""})
    counts["videos.csv"] = write_csv(out / "videos.csv", videos)

    # summary, per-video, candidates ---------------------------------------
    summ = read_csv(RES / "unified" / "summary_starts.csv")
    counts["benchmark_summary.csv"] = write_csv(out / "benchmark_summary.csv", [
        {**mcols(r["method"]), **{k: r[k] for k in ("budget_per_min", "tolerance_s", "videos", "labels", "candidates",
                                                   "found", "precision", "recall", "f1", "macro_f1", "matched_mae_s")}}
        for r in summ])
    metrics = json.loads((RES / "unified" / "metrics_starts.json").read_text(encoding="utf-8"))
    per = []
    for v in metrics["videos"]:
        for mid, budgets in v["metrics"].items():
            for b, tols in budgets.items():
                for t, x in tols.items():
                    per.append({"video_id": v["video_id"], "dish": v["dish"], **mcols(mid), "budget_per_min": b,
                                "tolerance_s": t, "answers": v["label_boundaries"], "candidates": x["candidates"],
                                "found": x["found"], "precision": round(x["precision"], 4),
                                "recall": round(x["recall"], 4), "f1": round(x["f1"], 4),
                                "mean_error_s": "" if x["mean_error_s"] is None else round(x["mean_error_s"], 3)})
    counts["benchmark_per_video.csv"] = write_csv(out / "benchmark_per_video.csv", per)
    cand_rows, cands = [], {}
    for f in sorted((RES / "unified" / "candidates").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        cands[rec["video_id"]] = rec["methods"]
        for mid, budgets in rec["methods"].items():
            for b, times in budgets.items():
                for t in times:
                    cand_rows.append({"video_id": rec["video_id"], "method_id": mid, "method": cat[mid]["name"],
                                      "budget_per_min": b, "time_s": t})
    counts["candidates.csv"] = write_csv(out / "candidates.csv", cand_rows)

    # rankings at 2/4/8 per minute, ±3 and ±5 s ------------------------------
    idx = {(r["method"], r["budget_per_min"], float(r["tolerance_s"])): r for r in summ}
    rank = []
    for b in BUDGETS:
        mids = sorted({m for (m, bb, _) in idx if bb == b})
        order5 = sorted(mids, key=lambda m: -float(idx[(m, b, 5.0)]["f1"]))
        order3 = sorted(mids, key=lambda m: -float(idx[(m, b, 3.0)]["f1"]))
        for mid in order5:
            row = {"budget_per_min": b, **mcols(mid), "candidates": idx[(mid, b, 5.0)]["candidates"]}
            for t, order in ((3.0, order3), (5.0, order5)):
                x, u = idx[(mid, b, t)], idx[("uniform", b, t)]
                k = int(t)
                row |= {f"rank_{k}s": order.index(mid) + 1, f"precision_{k}s": x["precision"],
                        f"recall_{k}s": x["recall"], f"f1_{k}s": x["f1"],
                        f"f1_minus_uniform_{k}s": round(float(x["f1"]) - float(u["f1"]), 4)}
            rank.append(row)
    counts["ranking.csv"] = write_csv(out / "ranking.csv", rank)

    # density groups (coarse / medium / fine), ±3 and ±5 s ------------------
    agg = defaultdict(lambda: [0, 0, 0, 0])
    for v in metrics["videos"]:
        g = style[v["video_id"][7:]][0]
        for mid, budgets in v["metrics"].items():
            for b in BUDGETS:
                for t in TOLS:
                    x = budgets.get(b, {}).get(str(t))
                    if x is None:
                        continue
                    a = agg[(g, mid, b, t)]
                    a[0] += x["found"]; a[1] += v["label_boundaries"]; a[2] += x["candidates"]; a[3] += 1
    dens = []
    for (g, mid, b, t), (f, n, c, nv) in sorted(agg.items(), key=lambda kv: (["coarse", "medium", "fine"].index(kv[0][0]), kv[0][2], kv[0][3], kv[0][1])):
        p, r, f1 = prf(f, n, c)
        dens.append({"density_group": g, "videos": nv, **mcols(mid), "budget_per_min": b, "tolerance_s": t,
                     "answers": n, "candidates": c, "found": f, "precision": p, "recall": r, "f1": f1})
    counts["density_groups.csv"] = write_csv(out / "density_groups.csv", dens)

    # Gemma input ablation: full frame FP32 vs crop bf16 ---------------------
    abl = {(r["method"], r["budget_per_min"], float(r["tolerance_s"])): r
           for r in read_csv(RES / "ablation_egemma_roi_bf16" / "summary_starts.csv")}
    ab_rows = []
    for (mid, b, t), x in sorted(abl.items()):
        if not mid.startswith(("egemma_", "ptt_")) or (mid, b, t) not in idx:
            continue
        full = idx[(mid, b, t)]
        ab_rows.append({**mcols(mid), "budget_per_min": b, "tolerance_s": t,
                        "f1_full_frame_fp32": full["f1"], "f1_crop_bf16": x["f1"],
                        "f1_change": round(float(full["f1"]) - float(x["f1"]), 4),
                        "candidates_full": full["candidates"], "candidates_crop": x["candidates"]})
    counts["gemma_input_ablation.csv"] = write_csv(out / "gemma_input_ablation.csv", ab_rows)

    # spreadsheet answers: re-score saved candidates against the CSVs --------
    sp_per, sp_tot, agree = [], defaultdict(lambda: [0, 0, 0]), []
    for vid in sorted(sheets):
        xa, ds = sheet_bounds(vid), load_boundaries(samples[vid])
        for t in TOLS:
            m = match(ds, xa, t)["found"]
            p, r, f1 = prf(m, len(ds), len(xa))
            agree.append({"video_id": vid, "sheet": sheets[vid]["sheet"], "tolerance_s": t,
                          "dataset_boundaries": len(ds), "spreadsheet_boundaries": len(xa), "matched": m,
                          "share_of_dataset_in_spreadsheet": r, "share_of_spreadsheet_in_dataset": p,
                          "agreement_f1": f1})
        for mid, budgets in cands[vid].items():
            for b in BUDGETS:
                if b not in budgets:
                    continue
                c = budgets[b]
                for ref_name, ref in (("spreadsheet", xa), ("dataset", ds)):
                    for t in TOLS:
                        f = match(ref, c, t)["found"]
                        p, r, f1 = prf(f, len(ref), len(c))
                        sp_per.append({"video_id": vid, "sheet": sheets[vid]["sheet"], **mcols(mid),
                                       "budget_per_min": b, "reference": ref_name, "tolerance_s": t,
                                       "answers": len(ref), "candidates": len(c), "found": f,
                                       "precision": p, "recall": r, "f1": f1})
                        for scope in ("13 videos", "12 videos (no 필라프3)"):
                            if scope.startswith("12") and sheets[vid]["sheet"] == "필라프3":
                                continue
                            a = sp_tot[(scope, mid, b, ref_name, t)]
                            a[0] += f; a[1] += len(ref); a[2] += len(c)
    sp_sum = []
    for (scope, mid, b, ref_name, t), (f, n, c) in sorted(sp_tot.items()):
        p, r, f1 = prf(f, n, c)
        sp_sum.append({"video_set": scope, **mcols(mid), "budget_per_min": b, "reference": ref_name,
                       "tolerance_s": t, "answers": n, "candidates": c, "found": f,
                       "precision": p, "recall": r, "f1": f1})
    counts["spreadsheet_per_video.csv"] = write_csv(out / "spreadsheet_per_video.csv", sp_per)
    counts["spreadsheet_summary.csv"] = write_csv(out / "spreadsheet_summary.csv", sp_sum)
    counts["spreadsheet_label_agreement.csv"] = write_csv(out / "spreadsheet_label_agreement.csv", agree)

    # 장효준 run.py, its own protocol (3/min, ±1/2/5 s; frame-budget observation) --
    e109 = RES / "e109_run_all32"
    native = []
    for r in read_csv(e109 / "candidate_scores.csv"):
        mid = "e109_" + r["method"]
        native.append({"video_id": "sha256-" + r["video_id"], "method_id": mid,
                       "method": cat[mid]["name"] if mid in cat else "Uniform spacing (run.py)",
                       **{k: r[k] for k in r if k not in ("video_id", "method")}})
    counts["runpy_candidate_scores.csv"] = write_csv(out / "runpy_candidate_scores.csv", native)
    obs = []
    for r in read_csv(e109 / "aggregate_scores.csv"):
        mid = "e109_" + r["method"]
        obs.append({"method_id": mid, "method": cat[mid]["name"] if mid in cat else "Uniform spacing (run.py)",
                    **{k: r[k] for k in r if k != "method"}})
    counts["runpy_observation_scores.csv"] = write_csv(out / "runpy_observation_scores.csv", obs)

    for name, n in counts.items():
        print(f"{n:8d} rows  {name}")


if __name__ == "__main__":
    main()
