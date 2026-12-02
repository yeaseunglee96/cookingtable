"""Score 4-22 on the 4-20 locked clips with 4-20's unchanged agreement rule."""

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P727 = ROOT / "experiments/boundary_detection/20261113_S15P31E109-727_27b_bigtrain"
sys.path.insert(0, str(P727))
import agree as A  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--model", required=True)
    args = ap.parse_args()
    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))["clips"]
    baseline = json.loads((P727 / "runs/20261113_run1/agree.json").read_text(encoding="utf-8"))["models"]["half"]
    if len(manifest) != 59 or baseline["den"] != 11004 or baseline["hit"] != 7304:
        raise ValueError("locked set or baseline changed")
    new, old, by_group = {}, {}, {}
    failed = missing = 0
    for cid, clip in manifest.items():
        teacher = json.loads((pathlib.Path(args.teacher) / f"{cid}_o0.json").read_text(encoding="utf-8"))["rows"]
        path = pathlib.Path(args.model) / f"{cid}.json"
        if path.exists():
            result = json.loads(path.read_text(encoding="utf-8"))
            failed += not result.get("ok", False)
            rows = result.get("rows") or []
        else:
            missing += 1
            rows = []
        new[cid] = A.clip_tally(teacher, rows, clip["seconds"])
        old_clip = baseline["per_clip"][cid]
        old[cid] = (old_clip["hit"], old_clip["den"], 0, 0)
        if old[cid][1] != new[cid][1]:
            raise ValueError("Sonnet denominator drift: " + cid)
        for group in (clip.get("source_group"), clip.get("locked_set")):
            g = by_group.setdefault(group, {"clips": 0, "new_hit": 0, "old_hit": 0, "den": 0})
            g["clips"] += 1
            g["new_hit"] += new[cid][0]
            g["old_hit"] += old[cid][0]
            g["den"] += new[cid][1]
    hit = sum(v[0] for v in new.values())
    den = sum(v[1] for v in new.values())
    if den != 11004:
        raise ValueError("total denominator drift")
    result = dict(definition="4-20 agree.py clip_tally; Sonnet answer agreement, not human accuracy",
                  clips=len(manifest), model_missing=missing, model_read_failed=failed,
                  hit=hit, den=den, value=hit / den, baseline_hit=7304,
                  baseline_value=7304 / den, difference=(hit - 7304) / den,
                  difference_ci95=A.boot(new, old, sorted(new)),
                  exploratory_criterion=missing == 0 and failed == 0 and hit / den >= 0.684,
                  by_group={k: dict(v, new_value=v["new_hit"] / v["den"],
                                    old_value=v["old_hit"] / v["den"])
                            for k, v in by_group.items()},
                  per_clip={k: dict(new_hit=new[k][0], old_hit=old[k][0], den=new[k][1],
                                    group=manifest[k].get("source_group")) for k in sorted(new)})
    (HERE / "agreement.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("clips", "model_missing", "model_read_failed", "hit", "den", "value", "difference", "difference_ci95", "exploratory_criterion")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
