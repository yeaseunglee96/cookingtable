import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rescue = json.loads((ROOT / "outputs/short_action_rescue_results.json").read_text(encoding="utf-8"))
flow = json.loads((ROOT / "outputs/flow_boundary_results.json").read_text(encoding="utf-8"))
clip = json.loads((ROOT / "outputs/dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))

targets = [18, 23, 40, 47, 53, 58, 71, 79, 84, 93, 104]
short_targets = [18, 53, 84]
# Candidate-to-action matches were independently checked in the caption-free
# cropped contact sheets. The proposed signals never read these labels.
audited = {
    "kts16": {23: 24, 40: 40, 47: 47, 58: 58, 71: 71, 79: 79, 93: 93, 104: 105},
    "kts20": {18: 18, 23: 24, 40: 40, 47: 47, 58: 58, 71: 71, 79: 79, 93: 93, 104: 103},
    "kts16_local_flow_plus4": {18: 17.52, 23: 24, 40: 40, 47: 47, 58: 58,
                                71: 71, 79: 79, 84: 83.28, 93: 93, 104: 105},
    "full_flow20_prior_method": {18: 17.76, 23: 23.28, 40: 39.84, 47: 48.72,
                                 53: 52.08, 58: 57.36, 71: 70.8, 79: 78.72,
                                 84: 83.52, 93: 92.88, 104: 103.92},
}
candidates = {
    "kts16": clip["conditions"]["16"]["clip"]["candidates_s"],
    "kts20": clip["conditions"]["20"]["clip"]["candidates_s"],
    "kts16_local_flow_plus4": rescue["combined20_candidates_s"],
    "full_flow20_prior_method": flow["conditions"]["20"]["candidates_s"],
}

conditions = {}
for name, matches in audited.items():
    pred = candidates[name]
    assert all(any(abs(float(c) - t) < 0.02 for c in pred) for t in matches.values())
    tp = len(matches)
    p, r = tp / len(pred), tp / len(targets)
    conditions[name] = {
        "candidate_count": len(pred),
        "candidate_times_s": pred,
        "confirmed_target_events": tp,
        "target_event_precision": p,
        "target_event_recall": r,
        "target_event_f1": 2 * p * r / (p + r),
        "short_action_recall": sum(t in matches for t in short_targets) / len(short_targets),
        "confirmed_matches_target_to_candidate_s": matches,
        "missed_targets_s": [t for t in targets if t not in matches],
    }

result = {
    "video": rescue["video"],
    "targets_approx_s": targets,
    "short_action_targets_approx_s": short_targets,
    "audit_rule": "Action begins or is visibly ongoing in candidate +/-1s caption-excluded cooking crop; one candidate per target",
    "single_video_exploratory": True,
    "semantic_labels_produced_by_detection_models": False,
    "independent_video_vlm_tested": False,
    "conditions": conditions,
    "runtime": {
        "local_flow_extra_pass_one_run_s": rescue["runtime_wall_s"],
        "local_flow_extra_pass_frames": rescue["sampled_frames"],
        "full_flow_prior_pass_one_run_s": flow["runtime_s"],
        "full_flow_prior_pass_frames": flow["analyzed_frames"],
        "clip_feature_extraction_separate_one_run_s": json.loads((ROOT / "outputs/clip_gpu_runtime_check.json").read_text(encoding="utf-8"))["clip_feature_extraction_s_excluding_model_loading"],
        "end_to_end_measured": False,
    },
}
out = ROOT / "outputs/short_action_rescue_evaluation.json"
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({name: {k: v for k, v in c.items() if k in
                   ("candidate_count", "confirmed_target_events", "target_event_recall",
                    "target_event_precision", "short_action_recall", "missed_targets_s")}
                  for name, c in conditions.items()}, indent=2))
