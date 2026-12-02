"""1단계 27B(판독+묶기+한국어 학습)의 동사 채점. score_verb.py의 함수·표를 그대로 쓰고 score_verb.json은 덮지 않는다.
python score_verb1.py → score_verb1.json
"""
import json, pathlib
import score_verb as V

ME = pathlib.Path(__file__).resolve().parent
R = {k: V.load(p)[0] for k, p in [("sonnet", V.SRC["sonnet"]), ("q27_read", V.SRC["q27_read"]), ("q27_all", ME / "runs/20261113_run1/out/out_b/seq")]}
T = {k: V.tally(r) for k, r in R.items()}
res = {k: {s: dict(verb=V.rate(T[k], vids, 0), both=V.rate(T[k], vids, 2)) for s, vids in V.SETS.items()} for k in T}
res["q27_all"]["minus_sonnet"] = {s: dict(verb=[V.rate(T["q27_all"], vids, 0) - V.rate(T["sonnet"], vids, 0), V.boot(T["q27_all"], T["sonnet"], vids, 0)],
                                         both=[V.rate(T["q27_all"], vids, 2) - V.rate(T["sonnet"], vids, 2), V.boot(T["q27_all"], T["sonnet"], vids, 2)]) for s, vids in V.SETS.items()}
(ME / "score_verb1.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False))
