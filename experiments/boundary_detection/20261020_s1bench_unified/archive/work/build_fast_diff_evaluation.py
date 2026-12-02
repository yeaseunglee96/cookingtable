import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "outputs"
diff = json.loads((out / "fast_frame_diff_results.json").read_text(encoding="utf-8"))
flow = json.loads((out / "flow_boundary_results.json").read_text(encoding="utf-8"))
clip = json.loads((out / "dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))

gt = [18, 23, 40, 47, 53, 58, 71, 79, 84, 93, 104]
diff_matches = {18:19.2,23:23.04,40:39.36,47:46.56,53:52.08,58:57.36,
                71:71.04,79:78.48,84:83.52,93:92.64,104:104.4}
flow_matches = {18:17.76,23:23.28,40:39.84,47:48.72,53:52.08,58:57.36,
                71:70.8,79:78.72,84:83.52,93:92.88,104:103.92}
kts_matches = {
    16:{23:24,40:40,47:47,58:58,71:71,79:79,93:93,104:105},
    20:{18:18,23:24,40:40,47:47,58:58,71:71,79:79,93:93,104:103},
}
flow20 = flow["conditions"]["20"]["candidates_s"]
score_at = {round(x["t_s"],2):x["score"] for x in flow["signal"]}
flow_ranked = sorted(flow20, key=lambda t:-score_at[round(t,2)])

conditions={}
for name,n,pred,matches in [
    *( ("fast_diff",n,diff["candidates_by_budget_s"][str(n)],diff_matches)
      for n in (12,16,20)),
    *( ("full_flow",n,sorted(flow_ranked[:n]),flow_matches)
      for n in (12,16,20)),
    *( ("clip_kts",n,clip["conditions"][str(n)]["clip"]["candidates_s"],kts_matches[n])
      for n in (16,20)),
]:
    visible={g:p for g,p in matches.items() if any(abs(float(p)-float(t))<.02 for t in pred)}
    tp=len(visible); precision=tp/n; recall=tp/len(gt)
    conditions[f"{name}_{n}"]={
        "candidates_s":pred,"candidate_count":n,
        "semantically_confirmed_target_events":tp,
        "target_event_recall":recall,"target_event_precision":precision,
        "target_event_f1":2*precision*recall/(precision+recall),
        "target_to_candidate_s":visible,
        "missed_target_onsets_approx_s":[g for g in gt if g not in visible],
    }

result={
    "video":diff["video"],
    "target_onsets_approx_s":gt,
    "audit_rule":"Action begins or is visibly ongoing within candidate +/-1s in caption-excluded cooking crop; distinct candidate per target",
    "single_video_exploratory":True,
    "detection_models_did_not_produce_action_labels":True,
    "independent_video_vlm_tested":False,
    "conditions":conditions,
    "runtime":{"fast_diff_median_s_three_sequential_runs":1.11,
               "full_flow_single_run_s":flow["runtime_s"],
               "both_methods_sampled_frames":542,
               "video_vlm_cost_measured":False},
}
(out/"fast_frame_diff_evaluation.json").write_text(
    json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
for key,value in conditions.items():
    print(key,value["semantically_confirmed_target_events"],"/11")
