"""Measure scoring misses that conflict with another existing human label.

This does not adjudicate the video or change the reference labels. It only
identifies annotator-seconds where the same prediction matches another
annotator's ingredient key at that second.
"""

import collections
import json

from audit import HERE, P701, P759, S


def main():
    manifest = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
    source = P759 / "runs/20261113_run1/out/out_1s/seq"
    totals = collections.defaultdict(collections.Counter)
    videos = {}
    examples = collections.Counter()
    for video, meta in S.LABELS.items():
        rows = json.loads((source / (video + ".json")).read_text(encoding="utf-8"))["readings"]
        pred = S.per_second(rows, manifest[video]["seconds"])
        human = S.NS["human_seconds"](video)
        counts = collections.Counter()
        for t in range(len(pred)):
            active = [(who, label, keys) for who, seconds in human.items()
                      if (entry := seconds.get(t)) is not None
                      for label, keys in [entry] if keys]
            if not active:
                continue
            hits = [bool(S.NS["hit"](pred[t], keys)) for _, _, keys in active]
            counts["scored_annotator_seconds"] += len(active)
            counts["scoring_misses"] += hits.count(False)
            if len(active) < 2 or not any(hits) or all(hits):
                continue
            counts["mixed_hit_seconds"] += 1
            for (_, label, _), hit in zip(active, hits):
                if not hit:
                    counts["disputed_miss_annotator_seconds"] += 1
                    examples[(video, label, pred[t])] += 1
        totals[meta["set"]].update(counts)
        videos[video] = dict(set=meta["set"], **counts)
    expected = json.loads((HERE / "audit.json").read_text(encoding="utf-8"))["summary"]
    for group in ("team16", "ek7"):
        assert totals[group]["scored_annotator_seconds"] == expected[group]["den"]
        assert totals[group]["scoring_misses"] == expected[group]["miss"]
    out = {
        "definition": "same-second prediction hits at least one other annotator while missing this annotator; not adjudicated accuracy",
        "summary": {k: dict(v) for k, v in totals.items()},
        "videos": videos,
        "largest_disputed_misses": [dict(video=v, human_label=l, prediction=p, annotator_seconds=n)
                                   for (v, l, p), n in examples.most_common(25)],
    }
    (HERE / "reference_conflicts.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
