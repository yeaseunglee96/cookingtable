"""Post-hoc sensitivity for two visibly common ingredient name variants.

Both models are rescored by the same fixed mapping. The locked original score
remains primary; this analysis cannot establish human-ground-truth accuracy.
"""

import argparse
import json
import pathlib

from score import A, HERE

ALIASES = {"scallion": "green onion", "nori": "seaweed"}


def canonical(value):
    return ALIASES.get(A.norm(value), A.norm(value))


def same_alias(a, b):
    a, b = canonical(a), canonical(b)
    if a in A.EMPTY or b in A.EMPTY:
        return False
    if a == b:
        return True
    a_words, b_words = set(a.split()), set(b.split())
    return a_words <= b_words or b_words <= a_words


def main():
    ap = argparse.ArgumentParser()
    for name in ("manifest", "teacher", "model", "half"):
        ap.add_argument("--" + name, required=True)
    args = ap.parse_args()
    clips = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))["clips"]
    out = {"mapping": ALIASES, "selection": "post-hoc two largest clear name-variant pairs; same mapping for both models", "models": {}}
    tallies = {}
    for name, directory in (("trained_27b", args.model), ("half_baseline", args.half)):
        original = alias = den = 0
        gained = {}
        per_clip = {}
        for cid, meta in clips.items():
            teacher = json.loads((pathlib.Path(args.teacher) / f"{cid}_o0.json").read_text(encoding="utf-8"))["rows"]
            model = json.loads((pathlib.Path(directory) / f"{cid}.json").read_text(encoding="utf-8"))["rows"]
            t_names = A.per_second(teacher, meta["seconds"])
            m_names = A.per_second(model, meta["seconds"])
            clip_alias = clip_den = 0
            for t, m in zip(t_names, m_names):
                if A.norm(t) in A.EMPTY:
                    continue
                den += 1
                old, new = A.same(t, m), same_alias(t, m)
                original += old
                alias += new
                clip_alias += new
                clip_den += 1
                if new and not old:
                    pair = f"{A.norm(t)} | {A.norm(m)}"
                    gained[pair] = gained.get(pair, 0) + 1
            per_clip[cid] = (clip_alias, clip_den)
        tallies[name] = per_clip
        out["models"][name] = dict(original_hit=original, alias_hit=alias, den=den,
                                    original_value=original / den, alias_value=alias / den,
                                    gained_pairs=gained)
    primary = json.loads((HERE / "agreement.json").read_text(encoding="utf-8"))
    assert (out["models"]["trained_27b"]["original_hit"], out["models"]["trained_27b"]["den"]) == (primary["hit"], primary["den"])
    assert (out["models"]["half_baseline"]["original_hit"], out["models"]["half_baseline"]["den"]) == (primary["baseline_hit"], primary["den"])
    out["alias_difference"] = out["models"]["trained_27b"]["alias_value"] - out["models"]["half_baseline"]["alias_value"]
    out["alias_difference_ci95"] = A.boot(tallies["trained_27b"], tallies["half_baseline"], sorted(clips))
    (HERE / "alias_sensitivity.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"models": out["models"], "alias_difference": out["alias_difference"],
                      "alias_difference_ci95": out["alias_difference_ci95"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
