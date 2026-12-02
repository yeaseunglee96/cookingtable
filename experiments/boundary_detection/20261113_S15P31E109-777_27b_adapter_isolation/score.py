"""Compare unadapted and adapted 27B with the unchanged 4-20 agreement rule."""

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
    for field in ("manifest", "teacher", "base", "trained"):
        ap.add_argument("--" + field, required=True)
    args = ap.parse_args()
    clips = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))["clips"]
    if len(clips) != 59:
        raise ValueError("locked 59 clips changed")
    primary = json.loads((P727 / "runs/20261113_run1/agree.json").read_text(encoding="utf-8"))["models"]["half"]
    if (primary["hit"], primary["den"]) != (7304, 11004):
        raise ValueError("4-20 half baseline changed")
    tallies = {"base": {}, "trained": {}}
    bad = {"base": {"missing": 0, "failed": 0}, "trained": {"missing": 0, "failed": 0}}
    by_group = {}
    for cid, meta in clips.items():
        teacher = json.loads((pathlib.Path(args.teacher) / f"{cid}_o0.json").read_text(encoding="utf-8"))["rows"]
        for name in tallies:
            p = pathlib.Path(getattr(args, name)) / f"{cid}.json"
            if p.exists():
                result = json.loads(p.read_text(encoding="utf-8"))
                rows = result.get("rows") or []
                bad[name]["failed"] += result.get("ok") is not True
            else:
                rows = []
                bad[name]["missing"] += 1
            tallies[name][cid] = A.clip_tally(teacher, rows, meta["seconds"])
        if tallies["base"][cid][1] != tallies["trained"][cid][1]:
            raise ValueError("Sonnet denominator drift: " + cid)
        group = meta["source_group"]
        g = by_group.setdefault(group, {"clips": 0, "base_hit": 0, "trained_hit": 0, "den": 0})
        g["clips"] += 1
        g["base_hit"] += tallies["base"][cid][0]
        g["trained_hit"] += tallies["trained"][cid][0]
        g["den"] += tallies["base"][cid][1]
    totals = {name: {"hit": sum(x[0] for x in per.values()),
                     "den": sum(x[1] for x in per.values()), **bad[name]}
              for name, per in tallies.items()}
    for values in totals.values():
        if values["den"] != 11004:
            raise ValueError("total denominator drift")
        values["value"] = values["hit"] / values["den"]
    if totals["trained"]["hit"] != 6644:
        raise ValueError("4-27 trained score drift")
    difference = totals["base"]["value"] - totals["trained"]["value"]
    ci = A.boot(tallies["base"], tallies["trained"], sorted(clips))
    out = dict(definition="4-20 agree.clip_tally; base minus trained; Sonnet agreement, not human accuracy",
               clips=len(clips), models=totals, difference=difference, difference_ci95=ci,
               prereg_signal=all(v["missing"] == 0 and v["failed"] == 0 for v in totals.values())
                             and difference >= 0.020 and ci[0] > 0,
               by_group={k: dict(v, base_value=v["base_hit"] / v["den"],
                                 trained_value=v["trained_hit"] / v["den"])
                         for k, v in by_group.items()},
               per_clip={cid: dict(base_hit=tallies["base"][cid][0],
                                   trained_hit=tallies["trained"][cid][0],
                                   den=tallies["base"][cid][1],
                                   group=clips[cid]["source_group"])
                         for cid in sorted(clips)})
    (HERE / "agreement.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("clips", "models", "difference", "difference_ci95", "prereg_signal")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
