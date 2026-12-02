"""Boundary-only S1 audit; no action names or semantic matches are scored."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEW = json.loads((ROOT / "s1_multiscale_results.json").read_text(encoding="utf-8"))
FLOW = json.loads((ROOT / "flow_boundary_results.json").read_text(encoding="utf-8"))
OLD = json.loads((ROOT.parent / "outputs" / "fast_frame_diff_evaluation.json").read_text(encoding="utf-8"))
KTS = json.loads((ROOT / "kts_results.json").read_text(encoding="utf-8"))

# Provisional visually observable transition starts, including changes excluded
# from the earlier 11-action target list. Derived from the user's time ranges
# and an earlier caption-free visual review; not a blinded independent label set.
BOUNDARIES = [5, 13, 18, 23, 29, 40, 47, 53, 58, 71, 75, 79, 84, 93, 104, 111, 124]


def match(pred, tolerance=1.5):
    pred = sorted(float(x) for x in pred)
    gt = BOUNDARIES

    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i + 1, j), solve(i, j + 1)]
        error = abs(gt[i] - pred[j])
        if error <= tolerance:
            n, total, pairs = solve(i + 1, j + 1)
            options.append((n + 1, total + error, ((gt[i], pred[j], error),) + pairs))
        return max(options, key=lambda x: (x[0], -x[1]))

    n, error, pairs = solve(0, 0)
    matched_gt = {x[0] for x in pairs}
    return {
        "matched": n, "total_boundaries": len(gt), "recall": n / len(gt),
        "candidate_count": len(pred), "provisional_precision": n / len(pred),
        "mean_abs_error_s": error / n if n else None,
        "missed_boundary_s": [x for x in gt if x not in matched_gt],
        "matches": [{"boundary_s": a, "candidate_s": b, "error_s": e} for a, b, e in pairs],
    }


res = {
    "purpose": "S1 time-of-change retrieval only; action names ignored",
    "boundary_annotation_status": "provisional, single-reviewer, not exhaustive or independent",
    "reference_boundary_s": BOUNDARIES,
    "tolerance_s": 1.5,
    "selection_used_reference": False,
    "by_budget": {},
}
for k in (12, 16, 20):
    cond = NEW["conditions"][str(k)]
    flow = (FLOW["conditions"][str(k)]["candidates_s"] if str(k) in FLOW["conditions"]
            else OLD["conditions"][f"full_flow_{k}"]["candidates_s"])
    methods = {
        "frame_difference": cond["fast_s"],
        "difference_plus_slow": cond["hybrid_s"],
        "optical_flow": flow,
    }
    if k in (12, 20):
        methods["clip_kts"] = KTS["conditions"][f"kts_{k}"]["candidates_s"]
    res["by_budget"][str(k)] = {name: match(candidates) for name, candidates in methods.items()}
    for name, value in res["by_budget"][str(k)].items():
        print(k, name, value["matched"], value["missed_boundary_s"])

(ROOT / "s1_change_only_evaluation.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
