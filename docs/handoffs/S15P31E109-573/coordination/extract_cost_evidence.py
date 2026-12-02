"""Read historical receipts only. Never execute a benchmark or call a model."""
import hashlib
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[4]
OUT = pathlib.Path(__file__).resolve().parent
SOURCE = "experiments/frame_sampling/20261107_youtube_app_e2e/runs/summary.json"
raw = (ROOT / SOURCE).read_bytes()
data = json.loads(raw)
rows = []
# Preserve method and control strata; totals are CLI-reported components, not invoices.
for method, videos in data["runs"].items():
    for video_id, result in videos.items():
        video = data["videos"].get(video_id, {})
        calls = result.get("calls", [])
        values = [c.get("cli_reported_cost_usd") for c in calls]
        complete = bool(calls) and all(isinstance(v, (float, int)) and v >= 0 for v in values)
        duration = video.get("seconds")
        subtotal = sum(values) if complete else None
        rows.append({
            "method": method, "video_id": video_id, "duration_s": duration,
            "control": video.get("control"), "outcome": result.get("outcome"),
            "calls": calls, "reported_call_cost_usd": subtotal,
            "reported_call_cost_usd_per_video_minute": subtotal / (duration / 60) if subtotal is not None and duration else None,
            "missing_call_cost_count": sum(v is None for v in values),
            "timing_s": result.get("timing_s"),
            "actual_all_in_video_cost_usd": None,
            "excluded_or_unknown_costs": ["GPU read for hybrid methods", "warmup and idle", "upload/download", "storage", "human review and correction", "retries outside listed calls", "reward allocation", "tax and currency conversion"],
        })
summary = []
for method in data["runs"]:
    for control in (False, True):
        group = [r for r in rows if r["method"] == method and r["control"] is control]
        measured = [r["reported_call_cost_usd"] for r in group if r["reported_call_cost_usd"] is not None]
        summary.append({"method": method, "control": control, "n": len(group), "cost_observed_n": len(measured),
                        "reported_call_cost_median_usd": statistics.median(measured) if measured else None,
                        "all_in_cost_usd": None})
out = {"kind": "historical_cli_reported_component_cost", "source": SOURCE,
       "source_sha256": hashlib.sha256(raw).hexdigest(), "new_model_calls": 0,
       "claim_boundary": "Historical CLI-reported costs are not current app invoice costs or complete unit economics. No quality-equivalent saving is established.",
       "summary": summary, "rows": rows}
(OUT / "historical_cost_evidence.json").write_text(json.dumps(out, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"rows": len(rows), "groups": summary}, ensure_ascii=False))
