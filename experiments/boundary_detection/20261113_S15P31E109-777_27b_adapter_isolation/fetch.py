"""Copy this node's durable pod outputs from the network volume to the repo."""

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "experiments/boundary_detection/20261113_S15P31E109-727_27b_bigtrain"))
import s3put727 as source  # noqa: E402

PREFIX = "s15p31e109-777-27b-base/"
RUN = HERE / "runs/20261113_run1"


def fetch(prefix, target, suffix=None):
    target.mkdir(parents=True, exist_ok=True)
    copied = 0
    for page in source.s3.get_paginator("list_objects_v2").paginate(Bucket=source.B, Prefix=PREFIX + prefix):
        for obj in page.get("Contents", []):
            name = obj["Key"].removeprefix(PREFIX + prefix)
            if not name or (suffix and not name.endswith(suffix)):
                continue
            source.s3.download_file(source.B, obj["Key"], str(target / name))
            copied += 1
    return copied


if __name__ == "__main__":
    outputs = fetch("out/locked/", RUN / "out/locked", ".json")
    logs = fetch("logs/", RUN / "logs")
    print("outputs", outputs, "logs", logs)
