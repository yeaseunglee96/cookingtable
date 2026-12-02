"""Audit cross-category coverage of the collected, unlabeled 5-2 POV clips."""

import collections
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "data/ai_training_variety_20261113/manifest.json"
raw = SOURCE.read_bytes()
manifest = json.loads(raw)
clips = manifest["clips"]
pov = [clip for clip in clips if clip["kinds"]["촬영 방식"] == "1인칭"]
fields = ("장소", "조명", "요리 갈래", "편집", "화면 위 글자")

out = {
    "source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
    "source_sha256": hashlib.sha256(raw).hexdigest(),
    "definition": "5-2 manifest kinds as recorded from four representative frames per clip; not human-reviewed and not ingredient labels",
    "all_clips": len(clips),
    "first_person_clips": len(pov),
    "first_person_source_channels": len({clip["source_group"] for clip in pov}),
    "category_counts": {field: dict(sorted(collections.Counter(clip["kinds"][field] for clip in pov).items()))
                        for field in fields},
    "channels": dict(sorted(collections.Counter(clip["source_group"] for clip in pov).items())),
    "clip_source_pins": [{"clip_sha256": clip["clip_sha256"],
                          "source_group": clip["source_group"],
                          "video": clip["video"]}
                         for clip in sorted(pov, key=lambda x: x["clip_sha256"])],
    "human_reviewed_clips": sum(clip["human_reviewed"] is True for clip in pov),
}
assert (out["all_clips"], out["first_person_clips"], out["first_person_source_channels"], out["human_reviewed_clips"]) == (126, 13, 6, 0)
assert sum(out["category_counts"]["조명"].values()) == 13
(HERE / "variety_1p_coverage.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: out[key] for key in ("source_sha256", "first_person_clips", "first_person_source_channels", "category_counts", "human_reviewed_clips")}, ensure_ascii=False))
