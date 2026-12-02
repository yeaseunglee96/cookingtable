"""Validate the historical steak S1 archive without running inference."""

import argparse
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RUN = ROOT / "runs" / "historical_20261019"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.parse_args()

    scripts = list((ROOT / "scripts").glob("*.py"))
    json_files = list(RUN.glob("*.json"))
    reports = list(RUN.glob("*.md"))
    images = list(RUN.glob("*.jpg"))
    assert (len(scripts), len(json_files), len(reports), len(images)) == (9, 11, 8, 8)
    for item in json_files:
        with item.open(encoding="utf-8") as stream:
            json.load(stream)
    for report in reports:
        for target in re.findall(r"\]\(([^)]+)\)", report.read_text(encoding="utf-8")):
            if not target.startswith(("https://", "http://", "#")):
                assert (report.parent / target).exists(), (report.name, target)
    print("Historical archive validated: 9 scripts, 11 JSON, 8 reports, 8 images")


if __name__ == "__main__":
    main()
