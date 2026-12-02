import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
prior = json.loads((ROOT / "outputs/dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))
clip_runtime = json.loads((ROOT / "outputs/clip_gpu_runtime_check.json").read_text(encoding="utf-8"))
dino_runtime = prior
cost = json.loads((ROOT / "outputs/semantic_experiment_cost.json").read_text(encoding="utf-8"))

# Values below are the visually audited, distinct matches in
# outputs/semantic_boundary_audit.md. These are not model-produced labels.
audited = {
    "clip": {23: 24, 40: 40, 47: 47, 58: 58, 71: 71, 79: 79, 93: 93, 104: 105},
    "dinov3_base": {23: 24, 40: 40, 47: 47, 58: 58, 79: 79, 93: 93, 104: 103},
}
gt = [18, 23, 40, 47, 53, 58, 71, 79, 84, 93, 104]

models = {}
for name, matches in audited.items():
    candidates = prior["conditions"]["16"][name]["candidates_s"]
    tp = len(matches)
    precision = tp / len(candidates)
    recall = tp / len(gt)
    models[name] = {
        "candidates": len(candidates),
        "visually_confirmed_matches": tp,
        "target_event_precision": precision,
        "target_event_recall": recall,
        "target_event_f1": 2 * precision * recall / (precision + recall),
        "missed_target_onsets_approx_s": [t for t in gt if t not in matches],
        "confirmed_matches_approx_s": matches,
        "feature_extraction_s": clip_runtime["clip_feature_extraction_s_excluding_model_loading"] if name == "clip" else dino_runtime["dino_feature_extraction_s_excluding_model_download_and_loading"],
        "peak_allocated_gpu_mb": clip_runtime["clip_peak_allocated_gpu_mb"] if name == "clip" else dino_runtime["dino_peak_allocated_gpu_mb"],
        "kts_16_median_s": cost["kts_16_s"][name]["median_s"],
    }

result = {
    "video_s_approx": 137.28,
    "input_crops": 131,
    "sampling_fps": 1,
    "crop_xyxy": [40, 10, 350, 260],
    "target_onsets_visual_reannotation_approx_s": gt,
    "audit_rule": "Action visible in candidate +/-1s cooking-only crop; distinct one-to-one target matches",
    "metric_scope": "Precision/F1 relative to these 11 target events only; other valid actions among candidates count as non-target. Single video and one visual reviewer.",
    "decode_131_median_s": cost["decode_131_s"]["median_s"],
    "decode_scope": cost["decode_131_s"]["note"],
    "models": models,
    "independent_video_vlm_api_calls_measured": False,
    "vlm_token_or_money_cost_measured": False,
    "full_pipeline_wall_time_measured": False,
    "runtime_caveat": "Feature extraction measured once per model and excludes model load/decode; decode and KTS timed separately. Do not sum into a verified end-to-end latency.",
}
target = ROOT / "outputs/semantic_experiment_metrics.json"
target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(target)
