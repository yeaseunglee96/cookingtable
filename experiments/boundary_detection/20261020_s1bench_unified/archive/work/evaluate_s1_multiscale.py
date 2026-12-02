"""Evaluate locked S1 candidates against prior single-reviewer visual anchors."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "s1_multiscale_results.json").read_text(encoding="utf-8"))
KTS = json.loads((ROOT / "kts_results.json").read_text(encoding="utf-8"))
FLOW = json.loads((ROOT / "flow_boundary_results.json").read_text(encoding="utf-8"))
PREVIOUS = json.loads((ROOT.parent / "outputs" / "fast_frame_diff_evaluation.json").read_text(encoding="utf-8"))

# Approximate visible starts from the earlier caption-excluded visual audit.
# Ingredient identity is not asserted from the images alone.
ANCHORS = {
    "기름 바르기": 18, "예열 전 뚜껑 닫기": 23, "고기 올리기": 40,
    "첫 양념": 47, "둘째 양념": 53, "첫 굽기 전 뚜껑 닫기": 58,
    "양면 팬 뒤집기": 71, "뒤집은 면 첫 양념": 79,
    "뒤집은 면 둘째 양념": 84, "둘째 굽기 전 뚜껑 닫기": 93,
    "조리 후 뚜껑 열기": 104,
}


def evaluate(candidates, tolerance=1.5):
    gt = list(ANCHORS.items())
    pred = sorted(float(t) for t in candidates)

    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        choices = [solve(i + 1, j), solve(i, j + 1)]
        err = abs(gt[i][1] - pred[j])
        if err <= tolerance:
            n, total, pairs = solve(i + 1, j + 1)
            choices.append((n + 1, total + err, ((gt[i][0], gt[i][1], pred[j], err),) + pairs))
        return max(choices, key=lambda item: (item[0], -item[1]))

    count, total_error, pairs = solve(0, 0)
    found = {p[0] for p in pairs}
    return {
        "matched": count, "total": len(gt), "recall": count / len(gt),
        "candidate_count": len(pred), "target_precision": count / len(pred),
        "mean_abs_anchor_error_s": total_error / count if count else None,
        "missed": [name for name in ANCHORS if name not in found],
        "pairs": [{"action": name, "anchor_s": a, "candidate_s": b, "error_s": e}
                  for name, a, b, e in pairs],
    }


result = {
    "scope": "S1 candidate retrieval only; not VLM semantic accuracy or S4 final boundaries",
    "ground_truth": "single-reviewer approximate visible onsets from previous caption-excluded audit",
    "tolerance_s": 1.5,
    "selection_did_not_use_anchors": True,
    "conditions": {},
}
for n in (12, 16, 20):
    block = DATA["conditions"][str(n)]
    flow_candidates = (FLOW["conditions"][str(n)]["candidates_s"] if str(n) in FLOW["conditions"]
                       else PREVIOUS["conditions"][f"full_flow_{n}"]["candidates_s"])
    result["conditions"][str(n)] = {
        "fast_difference": evaluate(block["fast_s"]),
        "fast_plus_slow_quota": evaluate(block["hybrid_s"]),
        "optical_flow": evaluate(flow_candidates),
    }
    if n in (12, 20):
        result["conditions"][str(n)]["clip_kts"] = evaluate(
            KTS["conditions"][f"kts_{n}"]["candidates_s"])
    for name, score in result["conditions"][str(n)].items():
        print(n, name, score["matched"], score["missed"], round(score["mean_abs_anchor_error_s"], 2))

(ROOT / "s1_multiscale_evaluation.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
