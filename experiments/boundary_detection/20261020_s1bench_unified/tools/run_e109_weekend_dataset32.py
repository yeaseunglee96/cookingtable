"""Run 장효준's offline weekend benchmark (run.py) on Dataset/manifest.csv only.

run.py (experiments/boundary_detection/20261016_S15P31E109-31_weekend) is imported
unmodified; its SHA-256 is recorded in the run's protocol.json. Two things change, both
input selection only:

* ``reference_candidates`` returns just the Dataset/manifest.csv rows, skipping run.py's
  extra scan of working ``video/**/labels_*.csv`` files.
* ``--all-reviewed``: run.py keeps only review JSONs whose ``provenance.annotator_type`` is
  ``human`` or ``human_reviewed_ai``. Every Dataset video is human-reviewed, so this flag
  lets the 19 ``ai_recipe_review_draft`` videos through by presenting that type as
  ``human_reviewed_ai`` to run.py's private copy of the json module (nothing on disk and no
  other module is affected). protocol.json gets the true type back afterwards.

run.py's detectors never read labels, and no model is called (embed.py and s2_probe.py are
not run).

    python tools/run_e109_weekend_dataset32.py --repo C:/Users/SSAFY/projects/S15P31E109 \
        --out-dir results/e109_run_all32 --all-reviewed
    python tools/run_e109_weekend_dataset32.py --repo ... --all-reviewed --inventory-only
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
import types
from pathlib import Path

DRAFT = "ai_recipe_review_draft"


def load_run(repo: Path):
    here = repo / "experiments/boundary_detection/20261016_S15P31E109-31_weekend"
    spec = importlib.util.spec_from_file_location("weekend_run", here / "run.py")
    run = importlib.util.module_from_spec(spec)
    sys.modules["weekend_run"] = run
    spec.loader.exec_module(run)
    return run


def restrict_to_dataset(run):
    def dataset_only():
        with (run.ROOT / "Dataset/manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
            return [(run.input_path(r["annotation_path"]), run.input_path(r["review_path"]),
                     run.input_path(r["path"])) for r in csv.DictReader(stream)]
    run.reference_candidates = dataset_only


def admit_all_reviewed(run):
    """Give run.py a private json module whose loads() relabels human-reviewed drafts."""
    true_types = {}

    def loads(text, *a, **k):
        obj = json.loads(text, *a, **k)
        prov = obj.get("provenance") if isinstance(obj, dict) else None
        if isinstance(prov, dict) and prov.get("annotator_type") == DRAFT and prov.get("human_reviewed"):
            true_types[(obj.get("videos") or [{}])[0].get("sha256", "")[:12]] = DRAFT
            prov["annotator_type"] = "human_reviewed_ai"
        return obj

    proxy = types.ModuleType("json")
    proxy.__dict__.update(json.__dict__)
    proxy.loads = loads
    run.json = proxy
    return true_types


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run-id", default="all32")
    parser.add_argument("--out-dir", default="", help="write the run here instead of the repo's runs/ folder")
    parser.add_argument("--all-reviewed", action="store_true",
                        help="include every Dataset video (all are human-reviewed), not only "
                             "human / human_reviewed_ai provenance")
    parser.add_argument("--inventory-only", action="store_true",
                        help="print the admitted inputs and exit (no features, no outputs)")
    args = parser.parse_args()
    run = load_run(Path(args.repo))
    restrict_to_dataset(run)
    true_types = admit_all_reviewed(run) if args.all_reviewed else {}
    if args.inventory_only:
        items, excluded = run.inventory()
        print(json.dumps({"inputs": [{"id": i["id"], "label_sha256": i["label_sha256"],
                                      "boundaries": [b["time_s"] for b in i["boundaries"]],
                                      "reference_type": true_types.get(i["id"], i["reference_type"])}
                                     for i in items], "excluded": excluded}, ensure_ascii=False))
        return
    # Absolute: run.py hashes outputs through path_support, which resolves relative paths
    # against the repository root, not the working directory.
    out = Path(args.out_dir).resolve() if args.out_dir else run.HERE / "runs" / args.run_id
    run.execute(out)
    if true_types:
        proto_path = out / "protocol.json"
        proto = json.loads(proto_path.read_text(encoding="utf-8"))
        for item in proto["inputs"]:
            item["reference_type"] = true_types.get(item["id"], item["reference_type"])
        proto["wrapper_note"] = ("annotator_type filter bypassed for candidate generation on all Dataset "
                                 "videos; reference_type restored to the original provenance value")
        proto_path.write_text(json.dumps(proto, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
