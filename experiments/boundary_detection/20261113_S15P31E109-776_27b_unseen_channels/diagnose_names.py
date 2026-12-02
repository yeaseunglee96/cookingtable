"""List exact answer mismatches under the locked 4-20 comparison rule.

The counts are descriptive and do not change the preregistered agreement.
"""

import argparse
import collections
import json
import pathlib

from score import A, HERE


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--model", required=True)
    args = ap.parse_args()
    clips = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))["clips"]
    pairs = collections.Counter()
    by_clip = {}
    model_empty = 0
    for cid, meta in clips.items():
        teacher = json.loads((pathlib.Path(args.teacher) / f"{cid}_o0.json").read_text(encoding="utf-8"))["rows"]
        model = json.loads((pathlib.Path(args.model) / f"{cid}.json").read_text(encoding="utf-8"))["rows"]
        t_names = A.per_second(teacher, meta["seconds"])
        m_names = A.per_second(model, meta["seconds"])
        local = collections.Counter()
        for t, m in zip(t_names, m_names):
            if A.norm(t) in A.EMPTY or A.same(t, m):
                continue
            key = (A.norm(t), A.norm(m))
            pairs[key] += 1
            local[key] += 1
            model_empty += A.norm(m) in A.EMPTY
        by_clip[cid] = dict(miss=sum(local.values()), top_pairs=[dict(teacher=t, model=m, seconds=n)
                                                            for (t, m), n in local.most_common(5)])
    out = dict(definition="4-20 nonempty Sonnet reference seconds not matching via agree.same; no rescoring",
               total_miss=sum(pairs.values()), model_empty=model_empty,
               top_pairs=[dict(teacher=t, model=m, seconds=n) for (t, m), n in pairs.most_common(50)],
               by_clip=by_clip)
    (HERE / "name_mismatches.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(total_miss=out["total_miss"], model_empty=model_empty,
                          top_pairs=out["top_pairs"][:10]), ensure_ascii=False))


if __name__ == "__main__":
    main()
