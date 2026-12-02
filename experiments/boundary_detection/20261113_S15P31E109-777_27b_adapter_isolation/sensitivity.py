"""Secondary descriptive checks; never replaces the preregistered score."""

import argparse
import collections
import json
import pathlib

from score import A, HERE

ALIASES = {"scallion": "green onion", "nori": "seaweed"}  # 4-27 diagnosis, fixed before 4-28 result


def canon(value):
    normalized = A.norm(value)
    return ALIASES.get(normalized, normalized)


def same_alias(a, b):
    a, b = canon(a), canon(b)
    if a in A.EMPTY or b in A.EMPTY:
        return False
    if a == b:
        return True
    aw, bw = set(a.split()), set(b.split())
    return aw <= bw or bw <= aw


def main():
    ap = argparse.ArgumentParser()
    for field in ("manifest", "teacher", "base", "trained"):
        ap.add_argument("--" + field, required=True)
    args = ap.parse_args()
    clips = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))["clips"]
    totals = {name: collections.Counter() for name in ("base", "trained")}
    per_clip = {name: {} for name in totals}
    for cid, meta in clips.items():
        teacher = json.loads((pathlib.Path(args.teacher) / f"{cid}_o0.json").read_text(encoding="utf-8"))["rows"]
        names = {"teacher": A.per_second(teacher, meta["seconds"])}
        for model in totals:
            rows = json.loads((pathlib.Path(getattr(args, model)) / f"{cid}.json").read_text(encoding="utf-8"))["rows"]
            names[model] = A.per_second(rows, meta["seconds"])
        clip = {model: collections.Counter() for model in totals}
        for t in range(meta["seconds"]):
            ref = names["teacher"][t]
            if A.norm(ref) in A.EMPTY:
                continue
            for model in totals:
                value = names[model][t]
                clip[model]["den"] += 1
                clip[model]["original_hit"] += A.same(ref, value)
                clip[model]["alias_hit"] += same_alias(ref, value)
                clip[model]["blank"] += A.norm(value) in A.EMPTY
        for model in totals:
            totals[model].update(clip[model])
            per_clip[model][cid] = (clip[model]["alias_hit"], clip[model]["den"])
    primary = json.loads((HERE / "agreement.json").read_text(encoding="utf-8"))
    for model in totals:
        assert (totals[model]["original_hit"], totals[model]["den"]) == (
            primary["models"][model]["hit"], primary["models"][model]["den"])
    out = dict(definition="secondary same-two-aliases comparison and blank object frequency on Sonnet-nonempty seconds",
               aliases=ALIASES,
               models={model: dict(c, alias_value=c["alias_hit"] / c["den"],
                                   blank_value=c["blank"] / c["den"])
                       for model, c in totals.items()},
               alias_difference=(totals["base"]["alias_hit"] - totals["trained"]["alias_hit"]) / 11004,
               alias_difference_ci95=A.boot(per_clip["base"], per_clip["trained"], sorted(clips)))
    (HERE / "sensitivity.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
