"""Import 장효준's weekend run.py rankings into an s1bench run as ``e109_<method>``.

run.py stores every method's label-blind ranked candidate order per video (2 fps sample
indices; identical for every frame-rate budget). This takes the top k at s1bench's
2/4/8-per-minute budgets so both suites are scored by the same matcher and ground truth.

Reads ``<run-dir>/ranked_candidates.json`` (compact form) or, if absent, the original
``<run-dir>/selections/<id>/<method>_0.25.json`` files.

    python tools/import_e109_candidates.py --run-dir results/e109_run_all32 --out results/unified
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

FPS = 2.0


def load_rankings(run_dir: Path) -> dict:
    compact = run_dir / "ranked_candidates.json"
    if compact.exists():
        return json.loads(compact.read_text(encoding="utf-8"))["videos"]
    out = {}
    for f in sorted((run_dir / "selections").glob("*/*_0.25.json")):
        out.setdefault(f.parent.name, {})[f.stem.removesuffix("_0.25")] = \
            json.loads(f.read_text(encoding="utf-8"))["ranked_candidates"]
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True, help="run.py output folder")
    parser.add_argument("--out", required=True, help="s1bench results folder (with candidates/)")
    args = parser.parse_args()
    run_dir, out = Path(args.run_dir), Path(args.out)
    rankings = load_rankings(run_dir)
    for path in sorted((out / "candidates").glob("*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        ranked = rankings.get(rec["video_id"].removeprefix("sha256-"))
        if ranked is None:
            print("missing", rec["video_id"])
            continue
        for method, order in ranked.items():
            if method == "uniform":  # s1bench has its own uniform baseline
                continue
            rec["methods"][f"e109_{method}"] = {
                key: sorted(round(i / FPS, 3) for i in order[:k]) for key, k in rec["budget_counts"].items()}
        rec.setdefault("meta", {})["e109_source"] = str(run_dir)
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        print("imported", rec["video_id"])


if __name__ == "__main__":
    main()
