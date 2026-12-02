"""Independent Hungarian verification of frozen benchmark candidates.
Reads immutable Git objects and does not import benchmark or model code.
"""
import argparse
import csv
import hashlib
import io
import json
import platform
from pathlib import Path
import subprocess
import time

import numpy as np
import scipy
from scipy.optimize import linear_sum_assignment

ROOT = Path(__file__).resolve().parents[4]
SHA = "8f56c35ac5c3144a8aba0f30c47fa789c78356b0"
U = "experiments/boundary_detection/20261020_s1bench_unified/"
METHODS = ["egemma_kts_1fps", "clip_rbf_pelt_budget", "e109_lab_tw5", "frame_difference_4fps", "uniform"]


def git_bytes(path):
    return subprocess.check_output(["git", "show", SHA + ":" + path], cwd=ROOT)


def csv_rows(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def solve(gt, pred, tolerance):
    """Bipartite assignment with dummy vertices; different solver from s1bench DP."""
    n, m = len(gt), len(pred)
    if not n or not m:
        return 0, 0.0
    delta = np.abs(np.asarray(gt)[:, None] - np.asarray(pred)[None, :])
    penalty = (n + m + 1) * (tolerance + 1)
    costs = np.zeros((n + m, n + m), dtype=float)
    costs[:n, :m] = np.where(delta <= tolerance, delta, penalty * (n + m + 1))
    costs[:n, m:] = penalty
    costs[n:, :m] = penalty
    rr, cc = linear_sum_assignment(costs)
    pairs = [(int(a), int(b)) for a, b in zip(rr, cc) if a < n and b < m and delta[a, b] <= tolerance]
    count = len(pairs)
    # Sorted interval greedy independently certifies maximum cardinality.
    i = j = greedy_count = 0
    a, b = sorted(gt), sorted(pred)
    while i < n and j < m:
        if abs(a[i] - b[j]) <= tolerance:
            greedy_count += 1
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    assert count == greedy_count, (count, greedy_count)
    return count, float(sum(delta[a, b] for a, b in pairs))


def main(output):
    output = Path(output)
    if output.exists():
        raise RuntimeError("Preserve existing evidence: output already exists")
    started = time.perf_counter()
    manifest_data = git_bytes("Dataset/manifest.csv")
    samples = csv_rows(manifest_data)
    refs, candidates, input_hashes = {}, {}, {}
    for sample in samples:
        vid = sample["video_id"]
        raw = git_bytes(sample["annotation_path"])
        assert hashlib.sha256(raw).hexdigest() == sample["annotation_sha256"]
        intervals = sorted((float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv_rows(raw))
        refs[vid] = sorted({round(s, 3) for s, _, _ in intervals[1:]})
        p = U + "runs/20261019_unified/candidates/" + vid + ".json"
        raw_c = git_bytes(p)
        data = json.loads(raw_c)
        assert data["oid"] == sample["oid"]
        assert data["annotation_sha256"] == sample["annotation_sha256"]
        candidates[vid] = data
        input_hashes[p] = hashlib.sha256(raw_c).hexdigest()
    assert len(refs) == 32 and sum(map(len, refs.values())) == 419
    old_rows = csv_rows(git_bytes(U + "runs/20261019_unified/summary_starts.csv"))
    old = {(r["method"], r["budget_per_min"], float(r["tolerance_s"])): r for r in old_rows}
    summaries, mismatches = [], []
    per_video = []
    for method in METHODS:
        for budget in ["2", "4", "8"]:
            for tol in [0.5, 1.0, 3.0, 5.0]:
                rows = []
                for vid, gt in refs.items():
                    pred = candidates[vid]["methods"][method][budget]
                    assert pred == sorted(set(pred))
                    found, err = solve(gt, pred, tol)
                    row = dict(video_id=vid, method=method, budget_per_min=int(budget),
                               tolerance_s=tol, found=found, candidates=len(pred), labels=len(gt),
                               total_error_s=err, f1=2 * found / (len(pred) + len(gt)))
                    rows.append(row)
                    per_video.append(row)
                tp, npred, ngt = (sum(r[k] for r in rows) for k in ["found", "candidates", "labels"])
                values = dict(found=tp, candidates=npred, labels=ngt, precision=tp / npred,
                              recall=tp / ngt, f1=2 * tp / (npred + ngt),
                              macro_f1=float(np.mean([r["f1"] for r in rows])),
                              matched_mae_s=sum(r["total_error_s"] for r in rows) / tp if tp else None)
                original = old[(method, budget, tol)]
                for field, actual in values.items():
                    if actual is None:
                        continue
                    expected = float(original[field])
                    allowance = 0 if field in ["found", "candidates", "labels"] else (0.00051 if field == "matched_mae_s" else 0.000051)
                    if abs(expected - actual) > allowance:
                        mismatches.append(dict(method=method, budget=budget, tolerance_s=tol,
                                               field=field, original=expected, independent=actual))
                summaries.append(dict(method=method, budget_per_min=int(budget), tolerance_s=tol, **values))
    report = dict(status="passed" if not mismatches else "failed",
                  baseline_commit=SHA, solver="scipy.optimize.linear_sum_assignment + sorted greedy cardinality",
                  scope="Frozen candidate and matching validation; no feature extraction, training or model calls",
                  videos=32, labels=419, methods=METHODS, summary_conditions=len(summaries),
                  video_conditions=len(per_video), mismatches=mismatches,
                  input_sha256=input_hashes, manifest_sha256=hashlib.sha256(manifest_data).hexdigest(),
                  code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__),
                  seconds=time.perf_counter()-started, summaries=summaries, per_video=per_video)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ["status", "summary_conditions", "video_conditions", "mismatches", "seconds"]}))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    main(parser.parse_args().output)
