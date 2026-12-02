"""Two-phase benchmark: (1) freeze candidates per video, (2) read labels and score.

    python -m s1bench run --out results/default
    python -m s1bench run --methods frame_difference_4fps,uniform --videos sha256-a466
    python -m s1bench evaluate --out results/unified --tolerances 3,5
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import time
from pathlib import Path

import numpy as np

from .dataset import DEFAULT_REPO, load_boundaries, load_manifest, repo_commit
from .evaluate import match
from .methods import CLIP_METHODS, DEFAULT_METHODS, EGEMMA_METHODS, PTT_METHODS, METHODS, VideoContext, budget_counts


def select(samples, ids):
    if not ids:
        return samples
    keys = [x.strip() for x in ids.split(",") if x.strip()]
    return [s for s in samples if any(s.video_id.startswith(k) or s.dish == k for k in keys)]


def predict(args):
    repo = Path(args.dataset_repo)
    out = Path(args.out)
    (out / "candidates").mkdir(parents=True, exist_ok=True)
    groups = {"default": DEFAULT_METHODS, "all": list(METHODS),
              "clip": sorted(CLIP_METHODS), "egemma": sorted(EGEMMA_METHODS - PTT_METHODS), "ptt": sorted(PTT_METHODS)}
    methods = [m for part in args.methods.split(",") for m in groups.get(part, [part])]
    unknown = [m for m in methods if m not in METHODS]
    if unknown:
        raise SystemExit(f"unknown methods: {unknown}; choose from {list(METHODS)}")
    clip_loader = None
    if CLIP_METHODS & set(methods):
        from .clip import lazy_loader
        clip_loader = lazy_loader(args.allow_download)
    egemma_loader = None
    if EGEMMA_METHODS & set(methods):
        from .egemma import lazy_loader as egemma_lazy
        egemma_loader = egemma_lazy()
    samples = select(load_manifest(repo), args.videos)
    run = {"dataset_repo": str(repo), "dataset_commit": repo_commit(repo),
           "methods": methods, "rates_per_min": [2, 4, 8], "python": platform.python_version(),
           "labels_used_for_candidate_selection": False, "videos": [], "skipped": []}
    for sample in samples:
        if sample.is_lfs_pointer():
            print(f"skip {sample.video_id}: Git LFS pointer, original not downloaded", flush=True)
            run["skipped"].append({"video_id": sample.video_id, "reason": "lfs_pointer"})
            continue
        path = out / "candidates" / f"{sample.video_id}.json"
        record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "video_id": sample.video_id, "oid": sample.oid, "video": str(sample.video.relative_to(repo)),
            "annotation_sha256": sample.annotation_sha256, "methods": {}, "runtime_s": {}}
        todo = [m for m in methods if m not in record["methods"] or args.force]
        ctx = VideoContext(sample, clip_loader, egemma_loader)
        for name, cached in record["methods"].items():
            ctx.seed(name, cached)
        for name in todo:
            t0 = time.perf_counter()
            try:
                result = ctx.method(name, lambda n=name: METHODS[n](ctx), force=True)
            except Exception as exc:  # keep other methods/videos running
                print(f"  {sample.video_id} {name} FAILED: {exc!r}", flush=True)
                record.setdefault("errors", {})[name] = repr(exc)
                continue
            record["methods"][name] = result
            record["runtime_s"][name] = round(time.perf_counter() - t0, 3)
            record.get("errors", {}).pop(name, None)
            print(f"  {sample.video_id} {name} {record['runtime_s'][name]}s", flush=True)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        if todo:
            record["duration_decoded_s"] = ctx.duration
            record["budget_counts"] = budget_counts(ctx.duration)
            if ctx.meta:
                record.setdefault("meta", {}).update(ctx.meta)
            if any(m in EGEMMA_METHODS for m in todo):
                from .egemma import TAG
                record.setdefault("meta", {})["egemma_features"] = TAG
            record["shared_stage_s"] = {k: round(v, 3) for k, v in ctx.timings.items()
                                        if not k.startswith("method:")}
            path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        ctx.release()
        run["videos"].append(sample.video_id)
        print(f"done {sample.video_id}", flush=True)
    (out / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")


def prf(found, labels, candidates):
    precision = found / candidates if candidates else 0.0
    recall = found / labels if labels else None
    f1 = (2 * precision * recall / (precision + recall)) if recall and precision else 0.0
    return precision, recall, f1


def evaluate(args):
    """Labels are opened only here, after every candidate file is written."""
    repo = Path(args.dataset_repo)
    out = Path(args.out)
    tolerances = [float(x) for x in args.tolerances.split(",")]
    by_id = {s.video_id: s for s in load_manifest(repo)}
    files = sorted((out / "candidates").glob("*.json"))
    if getattr(args, "videos", ""):
        keep = {s.video_id for s in select(list(by_id.values()), args.videos)}
        files = [f for f in files if f.stem in keep]
    per_video, totals = [], {}
    for f in files:
        rec = json.loads(f.read_text(encoding="utf-8"))
        sample = by_id[rec["video_id"]]
        gt = load_boundaries(sample, args.boundaries)
        item = {"video_id": sample.video_id, "dish": sample.dish, "source_group": sample.source_group,
                "label_boundaries": len(gt), "metrics": {}}
        for name, budgets in rec["methods"].items():
            for budget, cands in budgets.items():
                for tol in tolerances:
                    m = match(gt, cands, tol)
                    p_, r_, f_ = prf(m["found"], len(gt), len(cands))
                    item["metrics"].setdefault(name, {}).setdefault(budget, {})[str(tol)] = {
                        "found": m["found"], "candidates": len(cands), "precision": p_,
                        "recall": r_, "f1": f_, "mean_error_s": m["mean_error_s"]}
                    t = totals.setdefault((name, budget, tol), {"found": 0, "labels": 0,
                                                                "candidates": 0, "errors": [],
                                                                "videos": 0, "f1s": []})
                    t["found"] += m["found"]
                    t["labels"] += len(gt)
                    t["candidates"] += len(cands)
                    t["errors"] += [x["error_s"] for x in m["matches"]]
                    t["videos"] += 1
                    t["f1s"].append(f_)
        per_video.append(item)
    rows = []
    for (name, budget, tol), t in sorted(totals.items()):
        p_, r_, f_ = prf(t["found"], t["labels"], t["candidates"])
        rows.append({"method": name, "budget_per_min": budget, "tolerance_s": tol,
                     "videos": t["videos"], "labels": t["labels"], "candidates": t["candidates"],
                     "found": t["found"], "precision": round(p_, 4),
                     "recall": round(r_, 4) if r_ is not None else None, "f1": round(f_, 4),
                     "macro_f1": round(float(np.mean(t["f1s"])), 4),
                     "matched_mae_s": round(float(np.mean(t["errors"])), 3) if t["errors"] else None})
    suffix = args.boundaries.replace("+", "_") + (f"_{args.tag}" if getattr(args, "tag", "") else "")
    (out / f"metrics_{suffix}.json").write_text(json.dumps(
        {"boundaries": args.boundaries, "dataset_commit": repo_commit(repo), "tolerances_s": tolerances,
         "note": "Transition timestamps only (label text unused); every Dataset video counts as "
                 "equal ground truth. One-to-one matching; precision/recall/f1 are micro (pooled "
                 "over videos), macro_f1 averages per-video F1.",
         "totals": rows, "videos": per_video}, ensure_ascii=False, indent=1), encoding="utf-8")
    with (out / f"summary_{suffix}.csv").open("w", encoding="utf-8", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows, tolerances)


def print_table(rows, tolerances):
    table = {}
    for r in rows:
        table.setdefault((r["method"], r["budget_per_min"]), {})[r["tolerance_s"]] = r
    print(f"{'method':32} {'budget':>6} {'cands':>6} " +
          " ".join(f"{'P/R/F1@' + format(t, 'g') + 's':>17}" for t in tolerances))
    for (name, budget), cells in sorted(table.items(), key=lambda x: (x[0][1], x[0][0])):
        first = next(iter(cells.values()))
        parts = " ".join(f"{c['precision']:.2f}/{c['recall']:.2f}/{c['f1']:.2f}".rjust(17)
                         for c in (cells[t] for t in tolerances))
        print(f"{name:32} {budget:>6} {first['candidates']:>6} {parts}")


def main():
    p = argparse.ArgumentParser(prog="s1bench")
    p.add_argument("--dataset-repo", default=str(DEFAULT_REPO))
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="predict (label-blind) then evaluate")
    r.add_argument("--out", default="results/default")
    r.add_argument("--methods", default="default", help="comma list of methods or groups: default, all, clip, egemma, ptt")
    r.add_argument("--videos", default="", help="comma list of video_id prefixes or dish names")
    r.add_argument("--force", action="store_true", help="recompute cached candidates")
    r.add_argument("--allow-download", action="store_true", help="let CLIP download weights")
    r.add_argument("--boundaries", default="starts", choices=["starts", "starts-distinct", "starts+ends"])
    r.add_argument("--tolerances", default="0.5,1,3,5", help="seconds, comma list")
    r.add_argument("--predict-only", action="store_true")
    e = sub.add_parser("evaluate")
    e.add_argument("--out", default="results/default")
    e.add_argument("--boundaries", default="starts", choices=["starts", "starts-distinct", "starts+ends"])
    e.add_argument("--tolerances", default="0.5,1,3,5", help="seconds, comma list")
    e.add_argument("--videos", default="", help="restrict scoring to these video_id prefixes")
    e.add_argument("--tag", default="", help="suffix for output files")
    sub.add_parser("list", help="list methods and dataset availability")
    args = p.parse_args()
    if args.cmd == "list":
        print("methods:", ", ".join(METHODS))
        for s in load_manifest(Path(args.dataset_repo)):
            print(f"{s.video_id}  {'POINTER' if s.is_lfs_pointer() else 'local  '}  "
                  f"{s.width}x{s.height} {s.duration_s:7.1f}s  {s.dish}")
        return
    if args.cmd == "run":
        predict(args)
        if args.predict_only:
            return
    evaluate(args)


if __name__ == "__main__":
    main()
