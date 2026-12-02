"""Audit existing 1-second 27B ingredient errors without new model calls.

Uses the exact human-second and ingredient-hit definitions from 4-7. The
scoring denominator is annotator-seconds, so overlapping EPIC annotations
remain separate rather than silently turning into one consensus label.
"""

import collections
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P701 = ROOT / "experiments/boundary_detection/20261112_S15P31E109-701_apifree_pipeline"
P759 = ROOT / "experiments/boundary_detection/20261113_S15P31E109-759_27b_interval_1s"
sys.path.insert(0, str(P701))
import score as S  # noqa: E402


def audit():
    manifest = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
    source = P759 / "runs/20261113_run1/out/out_1s/seq"
    by_set = collections.defaultdict(lambda: collections.Counter())
    videos = {}
    all_spans = []
    span_stats = collections.defaultdict(lambda: collections.Counter())
    for video, meta in S.LABELS.items():
        rows = json.loads((source / (video + ".json")).read_text(encoding="utf-8"))["readings"]
        pred = S.per_second(rows, manifest[video]["seconds"])
        counts = collections.Counter()
        spans = []
        reference = collections.defaultdict(lambda: collections.Counter())
        for annotator, seconds in S.NS["human_seconds"](video).items():
            active = None
            for t, (label, keys) in sorted(seconds.items()):
                if not keys or t >= len(pred):
                    continue
                correct = bool(S.NS["hit"](pred[t], keys))
                counts["den"] += 1
                counts["hit"] += correct
                reference[label]["den"] += 1
                reference[label]["hit"] += correct
                if correct:
                    if active is not None:
                        spans.append(active)
                        active = None
                    continue
                counts["miss"] += 1
                kind = "blank_or_none" if pred[t] in ("", "none", "other") else "named_other"
                counts[kind] += 1
                # Merge only consecutive wrong seconds for the same annotator,
                # human label and predicted object. A brief wrong object is visible.
                if active and active["end_s"] == t and active["human_label"] == label and active["predicted_object"] == pred[t]:
                    active["end_s"] = t + 1
                else:
                    if active is not None:
                        spans.append(active)
                    active = dict(video=video, set=meta["set"], annotator=annotator,
                                  start_s=t, end_s=t + 1, human_label=label,
                                  predicted_object=pred[t], kind=kind)
            if active is not None:
                spans.append(active)
        if counts["den"] == 0:
            raise ValueError(f"no scored seconds: {video}")
        by_set[meta["set"]].update(counts)
        for span in spans:
            duration = span["end_s"] - span["start_s"]
            span_stats[meta["set"]]["all_spans"] += 1
            if duration >= 10:
                span_stats[meta["set"]]["spans_10s_plus"] += 1
                span_stats[meta["set"]]["miss_seconds_in_10s_plus"] += duration
        videos[video] = dict(set=meta["set"], **counts,
                             value=counts["hit"] / counts["den"],
                             longest_misses=sorted(spans, key=lambda x: x["end_s"] - x["start_s"], reverse=True)[:8],
                             by_human_label={k: dict(v, value=v["hit"] / v["den"]) for k, v in sorted(reference.items())})
        all_spans.extend(spans)
    summary = {k: dict(v, value=v["hit"] / v["den"]) for k, v in by_set.items()}
    if (summary["team16"]["hit"], summary["team16"]["den"]) != (2161, 2745):
        raise ValueError(f"team16 score drift: {summary['team16']}")
    # EPIC has overlapping annotators, so use the archived score's exact numerator/denominator.
    score759 = json.loads((P759 / "score_ing.json").read_text(encoding="utf-8"))
    expected = score759["new"]["ek7"]
    if summary["ek7"]["hit"] != expected["hit"] or summary["ek7"]["den"] != expected["den"]:
        raise ValueError(f"ek7 score drift: {summary['ek7']} vs {expected}")
    source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    out = dict(source_commit=source_commit, source_node="4-24 / S15P31E109-759",
               definition="4-7 human_seconds + hit; annotator-second denominator",
               summary=summary, span_stats={k: dict(v) for k, v in span_stats.items()}, videos=videos,
               longest_misses=sorted(all_spans, key=lambda x: x["end_s"] - x["start_s"], reverse=True)[:30])
    (HERE / "audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, data in summary.items():
        print(name, data)


if __name__ == "__main__":
    audit()
