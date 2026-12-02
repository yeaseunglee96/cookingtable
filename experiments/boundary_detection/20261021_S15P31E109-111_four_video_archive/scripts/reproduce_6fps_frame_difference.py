"""Label-blind 6fps vs prior 4fps S1 frame-difference experiment.

Only the sampling rate changes from the matched-input 4fps experiment.
ROI, 160x160 preprocessing, difference energy, scoring, and 3s NMS match it.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
from reproduce_labeled_s1_benchmark import diff_energy, peak_score, ranked_peaks
from reproduce_flowgebd_pt_fn_pilot import match
from reproduce_flowgebd_paper_near import ROOT, decode

FPS = 6
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "frame_difference_6fps_results.json"


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {
        "fps": FPS, "roi": "(26,14,275,169) after scale 320x180",
        "grayscale_input": "same 160x160 ROI as matched-input 4fps run; no extra blur",
        "difference": "abs pixel diff >20; mean of top 4 of 4x4 tile change fractions",
        "scoring": "0.5 normalized energy + 0.5 normalized positive onset against past 1s median",
        "selection": "local peaks, rank by score, 3-second minimum gap",
        "budget_candidates_per_min": [2, 4, 8],
        "labels_used_for_selection": False}, "videos": []}
    for block in source["videos"]:
        start = time.perf_counter()
        # The source collection may be regrouped under a participant folder.
        # Resolve the exact filename rather than assuming its parent directory.
        matches = [p for p in ROOT.rglob(block["video"]) if p.is_file()]
        if len(matches) != 1:
            raise RuntimeError(f"expected one source video, found {len(matches)}: {block['video']}")
        video = matches[0]
        frames = decode(video, fps=FPS)
        energy = np.array([0.] + [diff_energy(frames[i], frames[i-1])
                                  for i in range(1, len(frames))])
        times = np.arange(len(frames)) / FPS
        score = peak_score(energy, FPS)
        rank = ranked_peaks(times, score)
        candidates = {}
        for rate in (2, 4, 8):
            count = block["by_budget"][str(rate)]["candidate_count"]
            if len(rank) < count:
                raise RuntimeError(f"insufficient peaks: {video.name}, {rate}/min")
            candidates[str(rate)] = sorted(round(float(times[i]), 3) for i in rank[:count])
        item = {"video": block["video"], "frames": len(frames),
                "runtime_s": time.perf_counter()-start, "candidates_s": candidates}
        result["videos"].append(item)
        DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("done", block["video"], len(frames), round(item["runtime_s"], 1), flush=True)
    # All prediction lists have been written before any labels are used.
    for item, block in zip(result["videos"], source["videos"]):
        labels = block["label_boundary_s"]
        item["label_boundary_s"] = labels
        item["metrics"] = {rate: {str(t): match(labels, pred, t)
                                  for t in (.5, 1., 3.)}
                           for rate, pred in item["candidates_s"].items()}
    totals = {"labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
              "frames": sum(v["frames"] for v in result["videos"]),
              "runtime_s": sum(v["runtime_s"] for v in result["videos"])}
    for rate in ("2", "4", "8"):
        totals[rate] = {"candidates": sum(len(v["candidates_s"][rate]) for v in result["videos"])}
        for tol in (.5, 1., 3.):
            matches = [p for v in result["videos"]
                       for p in v["metrics"][rate][str(tol)]["matches"]]
            totals[rate][str(tol)] = {"found": len(matches),
                "recall": len(matches)/totals["labels"],
                "matched_mae_s": float(np.mean([p["error_s"] for p in matches])) if matches else None}
    result["totals"] = totals
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TOTAL", json.dumps(totals, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
