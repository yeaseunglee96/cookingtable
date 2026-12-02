"""Validation selection and sealed test evaluation of unreviewed AI references."""
import argparse
import json
from pathlib import Path
import time

import numpy as np

from ai50_model import atomic_json, eligible_boundaries, mode_mask, sha256

THRESHOLDS = [i / 10 for i in range(1, 10)]


def peaks(times, scores, valid, threshold, nms_s=2.0):
    # No artificial extrema at a clip edge. Plateau ties select earliest time.
    candidates = [i for i in range(1, len(times) - 1)
                  if valid[i] and scores[i] >= threshold and scores[i] > scores[i - 1]
                  and scores[i] >= scores[i + 1]]
    chosen = []
    for i in sorted(candidates, key=lambda i: (-float(scores[i]), float(times[i]))):
        if all(abs(times[i] - times[j]) >= nms_s - 1e-9 for j in chosen):
            chosen.append(i)
    return [float(times[i]) for i in sorted(chosen)]


def match_boundaries(predictions, references, tolerance):
    """Sorted interval graph: earliest feasible pair gives maximum cardinality.

    Pair order is deterministic; shifts describe this matching, not min-cost alignment.
    """
    p, r = sorted(map(float, predictions)), sorted(map(float, references))
    i = j = 0
    pairs = []
    while i < len(p) and j < len(r):
        if p[i] < r[j] - tolerance:
            i += 1
        elif r[j] < p[i] - tolerance:
            j += 1
        else:
            pairs.append((p[i], r[j]))
            i += 1
            j += 1
    return pairs


def counts_metric(tp, fp, fn):
    return {"tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp) if tp + fp else 0.,
            "recall": tp / (tp + fn) if tp + fn else 0.,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.}


def short_boundaries(meta):
    candidates = {float(s[k]) for s in meta["segments"] if s["end_s"] - s["start_s"] <= 3.
                  for k in ("start_s", "end_s")}
    return [float(t) for t in eligible_boundaries(meta) if any(abs(t - c) < 1e-7 for c in candidates)]


def score_split(videos, scores, threshold, mode):
    per_clip = []
    by_source = {}
    total = {str(t): [0, 0, 0] for t in (1, 3)}
    for meta, arrays in videos:
        pred = peaks(arrays["timestamps_s"], scores[meta["id"]], mode_mask(arrays, mode), threshold)
        ref = eligible_boundaries(meta).tolist()
        short = short_boundaries(meta)
        row = {"id": meta["id"], "source_identity": meta["source_identity"], "predictions_s": pred,
               "references_s": ref, "short_reference_count": len(short), "metrics": {}}
        source = by_source.setdefault(meta["source_identity"], {str(t): [0, 0, 0] for t in (1, 3)})
        for tolerance in (1, 3):
            pairs = match_boundaries(pred, ref, tolerance)
            tp, fp, fn = len(pairs), len(pred) - len(pairs), len(ref) - len(pairs)
            matched_p = {p for p, _ in pairs}
            matched_r = {r for _, r in pairs}
            short_missed = [r for r in short if r not in matched_r]
            row["metrics"][str(tolerance)] = {**counts_metric(tp, fp, fn), "pairs_s": pairs,
                "shifts_s": [p - r for p, r in pairs], "false_positives_s": [p for p in pred if p not in matched_p],
                "missed_references_s": [r for r in ref if r not in matched_r],
                "short_missed_s": short_missed, "short_omission_rate": len(short_missed) / len(short) if short else None}
            for accumulator in (total[str(tolerance)], source[str(tolerance)]):
                for i, n in enumerate((tp, fp, fn)):
                    accumulator[i] += n
        per_clip.append(row)
    short_n = sum(r["short_reference_count"] for r in per_clip)
    return {"reference_status": "unreviewed_ai_only", "threshold": threshold,
            "micro": {t: counts_metric(*n) for t, n in total.items()}, "per_clip": per_clip,
            "per_source": {s: {t: counts_metric(*n) for t, n in ts.items()} for s, ts in by_source.items()},
            "short_events": {str(t): {"count": short_n,
                "missed": sum(len(r["metrics"][str(t)]["short_missed_s"]) for r in per_clip),
                "omission_rate": sum(len(r["metrics"][str(t)]["short_missed_s"]) for r in per_clip) / short_n if short_n else None}
                for t in (1, 3)}}


def select_threshold(videos, scores, mode):
    if not videos or any(m["split"] != "validation" for m, _ in videos):
        raise ValueError("selection uses validation only")
    reports = [score_split(videos, scores, t, mode) for t in THRESHOLDS]
    best = max(reports, key=lambda r: (r["micro"]["1"]["f1"], -r["micro"]["1"]["fp"], r["threshold"]))
    return best, [{"threshold": r["threshold"], "micro": r["micro"]} for r in reports]


def baseline_raw(arrays, name):
    if name == "diff_peak":
        return np.linalg.norm(arrays["difference"], axis=1), arrays["difference_valid"].copy()
    x = arrays["embedding"]
    change = np.zeros(len(x), np.float64)
    change[1:] = np.linalg.norm(x[1:] - x[:-1], axis=1)
    valid = arrays["embedding_valid"].copy()
    valid[0] = False
    valid[1:] &= arrays["embedding_valid"][:-1]
    # Shared support already includes previous/current observations (difference branch).
    # Embedding change uses the same two frames, never the previous difference support.
    support = arrays["support_intervals_s"].copy()
    support[1:, 0] = np.minimum(support[1:, 0], arrays["timestamps_s"][:-1])
    return change, valid, support


def main():
    import torch
    torch.set_num_threads(2)
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, type=Path)
    args = p.parse_args()
    # Test is a separate command; training/selection never prints test metrics.
    frozen = json.loads((args.run / "selection.json").read_text(encoding="utf-8"))
    for name, digest in frozen["code_sha256"].items():
        if sha256(Path(__file__).parent / name) != digest:
            raise ValueError("training/evaluation code changed after selection; use frozen snapshot")
    from train import read_dataset, load_partition, predict_ensemble
    dataset_path = Path(frozen["dataset_path"])
    if sha256(dataset_path) != frozen["dataset_sha256"]:
        raise ValueError("dataset changed after selection")
    dataset = read_dataset(dataset_path)
    test = load_partition(dataset_path.parent.parent, dataset, "test")
    if {m["id"]: sha256(dataset_path.parent.parent / m["feature_path"]) for m, _ in test} != frozen["test_feature_sha256"]:
        raise ValueError("test features changed after selection")
    if (args.run / "test_results.json").exists():
        raise FileExistsError("test already evaluated; preserve original run")
    started = time.perf_counter()
    results = {}
    for mode, selection in frozen["models"].items():
        paths = [args.run / path for path in selection["checkpoints"]]
        if [sha256(path) for path in paths] != selection["checkpoint_sha256"]:
            raise ValueError("checkpoint changed after selection")
        scores, replay = predict_ensemble(paths, test, "cpu", replay=False)
        results[mode] = score_split(test, scores, selection["threshold"], mode)
    from ai50_model import interval_mask
    for name, config in frozen["baselines"].items():
        scores, items = {}, []
        for meta, a in test:
            raw, valid, *support = baseline_raw(a, name)
            b = dict(a)
            b["difference_valid"] = valid
            if support:
                b["supervision_valid"] = interval_mask(support[0], meta)
            scores[meta["id"]] = np.clip((raw - config["min"]) / max(config["max"] - config["min"], 1e-12), 0, 1)
            items.append((meta, b))
        results[name] = score_split(items, scores, config["threshold"], "difference")
    atomic_json(args.run / "test_results.json", {"selection_sha256": sha256(args.run / "selection.json"),
        "inference_evaluation_s": time.perf_counter() - started, "results": results,
        "limitations": "AI reference only. Four test originals from four groups; domain shift. Baseline scaled scores are not probabilities."})
    print(json.dumps({k: v["micro"] for k, v in results.items()}, indent=2))


if __name__ == "__main__":
    main()
