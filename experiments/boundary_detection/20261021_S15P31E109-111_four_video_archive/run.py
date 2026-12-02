"""Validate this historical S1 archive; does not rerun video inference."""

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RUN = ROOT / "runs" / "historical_20261019"
JSON_FILES = (
    "labeled_s1_benchmark.json",
    "flowgebd_paper_near_results.json",
    "flowgebd_matched_input_diff.json",
    "flowgebd_pt_fn_results.json",
    "frame_difference_6fps_results.json",
    "local_timestamp_refinement_results.json",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.parse_args()
    for filename in JSON_FILES:
        with (RUN / filename).open(encoding="utf-8") as stream:
            json.load(stream)
    with (RUN / "labeled_s1_benchmark.json").open(encoding="utf-8") as stream:
        benchmark = json.load(stream)
    assert len(benchmark["videos"]) == 4
    assert benchmark["design"]["rates_candidates_per_min"] == [2, 4, 8]
    assert len(list((ROOT / "scripts").glob("*.py"))) == 8
    print("Historical archive validated: 4 videos, 6 JSON files, 8 source scripts")


if __name__ == "__main__":
    main()
