"""Verify that 4-22's 65 training clips do not share 4-20 locked channels."""

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TRAIN = ROOT / "experiments/boundary_detection/20261112_S15P31E109-716_27b_sonnet_distill/runs/20261112_run1/train_manifest.json"
LOCKED = HERE / "runs/20261113_run1/manifest.json"

train = json.loads(TRAIN.read_text(encoding="utf-8"))["clips"]
locked = json.loads(LOCKED.read_text(encoding="utf-8"))["clips"]
train_groups = {v["source_group"] for v in train.values()}
locked_groups = {v["source_group"] for v in locked.values()}
train_sha = {v["clip_sha256"] for v in train.values()}
locked_sha = {v["clip_sha256"] for v in locked.values()}
result = dict(train_clips=len(train), train_channels=len(train_groups),
              locked_clips=len(locked), locked_channels=len(locked_groups),
              shared_channels=sorted(train_groups & locked_groups),
              shared_clips=sorted(train_sha & locked_sha))
assert (result["train_clips"], result["locked_clips"]) == (65, 59)
assert not result["shared_channels"] and not result["shared_clips"]
(HERE / "overlap_4_22.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=False))
