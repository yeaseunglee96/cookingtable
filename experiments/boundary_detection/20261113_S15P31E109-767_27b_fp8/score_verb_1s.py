"""마디 4-24 동사 채점: 731 score_verb.py의 load·tally·rate·boot를 고치지 않고 불러 센다(731 score_verb1.py와 같은 짜임, 입력 폴더만 다름).
python score_verb_1s.py <이름=답 폴더> ...   → 이 폴더 score_verb_1s.json
"""
import json, pathlib, sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261113_S15P31E109-731_27b_grouping"))
import score_verb as V  # noqa: E402

src = {"sonnet": V.SRC["sonnet"], "q27_all_3s": ME.parent / "20261113_S15P31E109-731_27b_grouping/runs/20261113_run1/out/out_b/seq"}
for a in sys.argv[1:]:
    k, p = a.split("=", 1); src[k] = pathlib.Path(p)
R = {k: V.load(p)[0] for k, p in src.items()}
T = {k: V.tally(r) for k, r in R.items()}
res = {k: {s: dict(verb=V.rate(T[k], vids, 0), both=V.rate(T[k], vids, 2)) for s, vids in V.SETS.items()} for k in T}
for k in T:
    if k != "q27_all_3s":
        res[k]["minus_3s"] = {s: dict(verb=[V.rate(T[k], vids, 0) - V.rate(T["q27_all_3s"], vids, 0), V.boot(T[k], T["q27_all_3s"], vids, 0)],
                                      both=[V.rate(T[k], vids, 2) - V.rate(T["q27_all_3s"], vids, 2), V.boot(T[k], T["q27_all_3s"], vids, 2)]) for s, vids in V.SETS.items()}
(ME / "score_verb_1s.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: {s: v for s, v in x.items() if s != "minus_3s"} for k, x in res.items()}, ensure_ascii=False))
