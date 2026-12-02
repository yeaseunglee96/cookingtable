"""Check whether scored blank ingredients occur with an active model action."""

import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P701 = ROOT / "experiments/boundary_detection/20261112_S15P31E109-701_apifree_pipeline"
P759 = ROOT / "experiments/boundary_detection/20261113_S15P31E109-759_27b_interval_1s"
sys.path.insert(0, str(P701))
import score as S  # noqa: E402

manifest = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
source = P759 / "runs/20261113_run1/out/out_1s/seq"
all_verbs = collections.Counter()
per_video = {}
for video, meta in S.LABELS.items():
    if meta["set"] != "ek7":
        continue
    rows = json.loads((source / (video + ".json")).read_text(encoding="utf-8"))["readings"]
    n = manifest[video]["seconds"]
    objects = S.per_second(rows, n)
    verbs = S.per_second([{**row, "object": row.get("verb", "")} for row in rows], n)
    counts = collections.Counter()
    unique_seconds = set()
    for annotator, seconds in S.NS["human_seconds"](video).items():
        for t, (label, keys) in seconds.items():
            if not keys or t >= len(objects) or objects[t] not in ("", "none", "other"):
                continue
            if S.NS["hit"](objects[t], keys):
                continue
            counts[verbs[t]] += 1
            unique_seconds.add(t)
    if counts:
        per_video[video] = {"annotator_seconds": sum(counts.values()),
                            "distinct_seconds": len(unique_seconds),
                            "model_verb_counts": dict(sorted(counts.items()))}
    all_verbs.update(counts)

assert sum(all_verbs.values()) == 151
assert all_verbs == {"none": 142, "idle": 9}
assert per_video["P05_08_s705"]["annotator_seconds"] == 133
out = {
    "definition": "Existing 4-7 human ingredient score errors where the 4-24 model object is blank/none/other, grouped by the model verb at the same second; denominator is annotator-seconds.",
    "source_node": "4-24 / S15P31E109-759",
    "first_person_videos": 7,
    "blank_object_miss_annotator_seconds": sum(all_verbs.values()),
    "model_verb_counts": dict(sorted(all_verbs.items())),
    "per_video": per_video,
    "interpretation_limit": "none/idle may reflect no visible active action, but this count alone does not adjudicate human labels or model correctness",
}
(HERE / "blank_action_context.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(out, ensure_ascii=False))
