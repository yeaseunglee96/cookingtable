"""Regenerate every follow-up analysis of the unified benchmark into results/analysis/.

Inputs: results/unified (candidates + metrics), results/xlsx_compare/xlsx_boundaries.json,
the feature cache (for the equal-count KTS runs) and Dataset labels. Budget 4/min, ±5 s
unless noted. Label text is used only for diagnosis tables, never for scoring.

    python tools/analyses.py
"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from s1bench.dataset import load_boundaries, load_intervals, load_manifest  # noqa: E402
from s1bench.evaluate import match  # noqa: E402
from s1bench.methods import kts_boundaries  # noqa: E402

UNI = HERE / "results/unified"
OUT = HERE / "results/analysis"
B, TOL = "4", 5.0
EG_CACHE = "egemma2_280tok_full_1fps_fp32"
TOP_METHOD = "egemma_kts_1fps"


def write_csv(name, rows):
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("wrote", name, len(rows))


def prf(found, refs, cands):
    p = found / cands if cands else 0.0
    r = found / refs if refs else 0.0
    return p, r, (2 * found / (refs + cands) if refs + cands else 0.0)


def merge_close(b, gap=3.0):
    out = []
    for t in b:
        if not out or t - out[-1] > gap:
            out.append(t)
    return out


def kind(label):
    s = label.replace(" ", "")
    if "뒤집" in s:
        return "flip"
    if "투입" in s or "넣" in s:
        return "add"
    if "저어" in s or "젓" in s or "저으" in s:
        return "stir"
    if "끓이" in s or "볶" in s:
        return "cook/fry (no stirring)"
    return "heat/off/wait/other"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    S = {s.video_id: s for s in load_manifest()}
    man = {}
    with (S[next(iter(S))].video.parents[3] / "Dataset/manifest.csv").open(encoding="utf-8") as fh:
        man = {r["video_id"]: r for r in csv.DictReader(fh)}
    recs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((UNI / "candidates").glob("*.json"))}
    GT = {v: load_boundaries(S[v]) for v in recs}
    X = json.loads((HERE / "results/xlsx_compare/xlsx_boundaries.json").read_text(encoding="utf-8"))
    methods = sorted(m for m in next(iter(recs.values()))["methods"] if B in next(iter(recs.values()))["methods"][m])

    def score(refs_by_vid, method, vids):
        f = r = c = 0
        per = {}
        for v in vids:
            cand = recs[v]["methods"][method][B]
            found = match(refs_by_vid[v], cand, TOL)["found"]
            per[v] = (found, len(refs_by_vid[v]), len(cand))
            f += found; r += len(refs_by_vid[v]); c += len(cand)
        return (f, r, c), per

    # 1. per-video P/R/F1 for every budgeted method (Dataset labels) ---------------------------
    rows, ranking = [], []
    for m in methods:
        (f, r, c), per = score(GT, m, recs)
        p, rr, f1 = prf(f, r, c)
        ranking.append((f1, m, p, rr, c))
        for v, (fv, rv, cv) in per.items():
            pv, rv_, fv1 = prf(fv, rv, cv)
            rows.append({"method": m, "video_id": v, "dish": S[v].dish, "annotator": man[v]["annotator"],
                         "answers": rv, "candidates": cv, "found": fv, "precision": round(pv, 4),
                         "recall": round(rv_, 4), "f1": round(fv1, 4)})
    write_csv("per_video_scores_4pm_5s.csv", rows)
    ranking.sort(reverse=True)
    top10 = [m for _, m, *_ in ranking[:10]]

    # 2. best / worst video per top-10 method, and per-video mean over the top 10 -------------
    pv = collections.defaultdict(dict)
    for r in rows:
        pv[r["method"]][r["video_id"]] = r["f1"]
    bw = []
    for m in top10:
        order = sorted(pv[m].items(), key=lambda kv: -kv[1])
        bw.append({"method": m, "pooled_f1": round(next(x[0] for x in ranking if x[1] == m), 4),
                   "best_video": order[0][0], "best_dish": S[order[0][0]].dish, "best_f1": order[0][1],
                   "second_video": order[1][0], "second_f1": order[1][1],
                   "worst_video": order[-1][0], "worst_dish": S[order[-1][0]].dish, "worst_f1": order[-1][1]})
    write_csv("best_worst_videos_top10.csv", bw)
    write_csv("video_mean_f1_top10.csv", sorted(
        ({"video_id": v, "dish": S[v].dish, "annotator": man[v]["annotator"], "answers": len(GT[v]),
          "mean_f1": round(float(np.mean([pv[m][v] for m in top10])), 4),
          "min_f1": min(pv[m][v] for m in top10), "max_f1": max(pv[m][v] for m in top10)} for v in recs),
        key=lambda r: -r["mean_f1"]))

    # 3. label structure per video + merged-cluster what-if ------------------------------------
    rows = []
    for v in recs:
        s = S[v]; iv = sorted(load_intervals(s)); b = GT[v]
        lens = np.array([e - st for st, e, _ in iv])
        clustered = sum(1 for i, t in enumerate(b) if any(abs(t - u) <= 3 for j, u in enumerate(b) if j != i))
        same = sum(1 for a, c in zip(iv, iv[1:]) if a[2].strip().casefold() == c[2].strip().casefold())
        cand = recs[v]["methods"][TOP_METHOD][B]
        f = match(b, cand, TOL)["found"]; p, r, f1 = prf(f, len(b), len(cand))
        mb = merge_close(b); fm = match(mb, cand, TOL)["found"]
        rows.append({"video_id": v, "dish": s.dish, "annotator": man[v]["annotator"], "duration_s": round(s.duration_s, 1),
                     "boundaries": len(b), "per_min": round(len(b) / s.duration_s * 60, 2),
                     "clustered_within_3s": round(clustered / len(b), 3), "intervals_under_3s": round(float((lens < 3).mean()), 3),
                     "longest_interval_s": round(float(lens.max()), 1), "intervals_over_60s": int((lens > 60).sum()),
                     "same_label_repeats": same, "egemma_kts_p": round(p, 3), "egemma_kts_r": round(r, 3),
                     "egemma_kts_f1": round(f1, 3), "boundaries_merged_3s": len(mb),
                     "egemma_kts_f1_merged": round(2 * fm / (len(mb) + len(cand)), 3)})
    write_csv("label_structure_per_video.csv", rows)

    # 4. rescoring without 장효준's videos, on both answer sets --------------------------------
    keep = [v for v in recs if man[v]["annotator"] != "장효준"]
    XS = {v: X[v]["boundaries"] for v in X}
    rows = []
    for ref_name, refs, vids in (("dataset", GT, keep), ("spreadsheet", XS, [v for v in keep if v in XS])):
        for m in methods:
            (f, r, c), _ = score(refs, m, vids)
            p, rr, f1 = prf(f, r, c)
            rows.append({"reference": ref_name, "videos": len(vids), "method": m, "answers": r, "candidates": c,
                         "found": f, "precision": round(p, 4), "recall": round(rr, 4), "f1": round(f1, 4)})
    write_csv("without_janghyojoon_4pm_5s.csv", sorted(rows, key=lambda r: (r["reference"], -r["f1"])))

    # 5. spreadsheet vs Dataset: decomposition for the top method ---------------------------
    xs_vids = list(X)
    cls = collections.Counter()
    for v in xs_vids:
        c = recs[v]["methods"][TOP_METHOD][B]
        hx = {p["candidate_s"] for p in match(XS[v], c, TOL)["matches"]}
        hd = {p["candidate_s"] for p in match(GT[v], c, TOL)["matches"]}
        cls.update("both" if t in hx and t in hd else "spreadsheet only" if t in hx else
                   "dataset only" if t in hd else "neither" for t in c)
    extra, ds_only, offs = collections.Counter(), [], []
    for v in xs_vids:
        m = match(GT[v], XS[v], TOL)
        got = {p["candidate_s"] for p in m["matches"]}
        lab = dict(zip(X[v]["boundaries"], X[v]["labels"]))
        extra.update(kind(lab[t]) for t in XS[v] if t not in got)
        ds_only += [{"sheet": X[v]["sheet"], "video_id": v, "time_s": g} for g in m["missed_s"]]
        offs += [p["candidate_s"] - p["label_boundary_s"] for p in m["matches"]]
    eq = {}
    for ref_name, refs in (("spreadsheet", XS), ("dataset", GT)):
        tot = collections.Counter()
        for v in xs_vids:
            x = np.load(HERE / "cache" / f"{v}.{EG_CACHE}.npz")["frames"].astype(float)
            k = len(refs[v])
            for name, cand in (("kts", kts_boundaries(x, k)),
                               ("uniform", [float(t) for t in np.linspace(0, len(x), k + 2)[1:-1]])):
                tot[name] += match(refs[v], cand, TOL)["found"]
            tot["refs"] += k
        eq[ref_name] = {n: round(tot[n] / tot["refs"], 4) for n in ("kts", "uniform")}
    o = np.array(offs)
    (OUT / "spreadsheet_vs_dataset_decomposition.json").write_text(json.dumps({
        "videos": len(xs_vids), "method": TOP_METHOD, "budget_per_min": 4, "tolerance_s": TOL,
        "candidate_classes": dict(cls), "spreadsheet_only_boundaries_by_type": dict(extra.most_common()),
        "dataset_only_boundaries": ds_only,
        "equal_count_f1 (k = number of answers)": eq,
        "shared_boundary_timing_spreadsheet_minus_dataset_s": {
            "n": len(o), "mean": round(float(o.mean()), 3), "median": round(float(np.median(o)), 3),
            "within_1s": round(float(np.mean(np.abs(o) <= 1)), 3), "within_2s": round(float(np.mean(np.abs(o) <= 2)), 3)}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote spreadsheet_vs_dataset_decomposition.json")

    # 6. label agreement on the 10 videos without 장효준 and 필라프3 (+ chance baselines) ------
    ten = [v for v in xs_vids if man[v]["annotator"] != "장효준" and X[v]["sheet"] != "필라프3"]
    rng = np.random.default_rng(0)
    rows = []
    for tol in (1.0, 2.0, 3.0, 5.0):
        f = nd = nx = fu = 0
        for v in ten:
            f += match(GT[v], XS[v], tol)["found"]; nd += len(GT[v]); nx += len(XS[v])
            fu += match(GT[v], list(np.linspace(0, S[v].duration_s, len(XS[v]) + 2)[1:-1]), tol)["found"]
        fr = [sum(match(GT[v], sorted(rng.uniform(0, S[v].duration_s, len(XS[v]))), tol)["found"] for v in ten)
              for _ in range(100)]
        rows.append({"tolerance_s": tol, "dataset_boundaries": nd, "spreadsheet_boundaries": nx, "matched": f,
                     "dataset_found_in_spreadsheet": round(f / nd, 3), "spreadsheet_found_in_dataset": round(f / nx, 3),
                     "agreement_f1": round(2 * f / (nd + nx), 3), "uniform_f1": round(2 * fu / (nd + nx), 3),
                     "random_f1_mean100": round(float(np.mean(fr)) * 2 / (nd + nx), 3)})
    write_csv("label_agreement_10videos.csv", rows)

    # 7. 토마토 파스타3: stir/simmer stretch caught by the top-6 methods ----------------------
    v = "sha256-d9d173a08b13"; band = (174.0, 341.0)
    inband = [t for t in XS[v] if band[0] <= t <= band[1]]
    rows = []
    for m in [x for _, x, *_ in ranking[:6]]:
        c = recs[v]["methods"][m][B]
        mx = match(XS[v], c, TOL); md = match(GT[v], c, TOL)
        rows.append({"method": m, "candidates": len(c), "band_candidates": sum(band[0] <= t <= band[1] for t in c),
                     "band_spreadsheet_answers": len(inband),
                     "band_caught": sum(band[0] <= p["label_boundary_s"] <= band[1] for p in mx["matches"]),
                     "f1_spreadsheet": round(2 * mx["found"] / (len(XS[v]) + len(c)), 3),
                     "f1_dataset": round(2 * md["found"] / (len(GT[v]) + len(c)), 3)})
    write_csv("pasta3_stir_simmer_band.csv", rows)


if __name__ == "__main__":
    main()
