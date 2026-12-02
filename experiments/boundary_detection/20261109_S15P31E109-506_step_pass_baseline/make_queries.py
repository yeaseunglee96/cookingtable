"""화면 판단기 질의 목록을 만든다(모델 호출 없음). python make_queries.py <주석 폴더> → pod/queries.json
선정 72편의 시각 있는 단계마다, 단계 시작부터 끝 + 60초까지 5초 간격으로 질의한다. 입력은 그 시점까지의 1초 프레임 8장뿐이다.
"""
import json, math, pathlib, random, re, sys

HERE = pathlib.Path(__file__).resolve().parent; D = pathlib.Path(sys.argv[1]); S = json.loads((HERE / "selection72.json").read_text(encoding="utf-8"))
c = json.loads((D / "annotation_json/complete_step_annotations.json").read_text(encoding="utf-8")); errs = {r["recording_id"]: r for r in json.loads((D / "annotation_json/error_annotations.json").read_text(encoding="utf-8"))}
tags = {(r, s["step_id"]): [x.get("tag") for x in (s.get("errors") or [])] for r, v in errs.items() for s in v.get("step_annotations", [])}
steps = []
for x in S:
    rid = x["recording_id"]; r = c[rid]
    for i, s in enumerate(r["steps"]):
        if s.get("start_time", -1) < 0 or s["end_time"] <= s["start_time"]:
            continue
        t = tags.get((rid, s["step_id"]), [])
        if "Missing Step" in t:
            continue
        desc = re.sub(r"^\s*[^-]{1,30}-\s*", "", s["description"]).strip() or s["description"]
        steps.append(dict(sid=f"{rid}#{i}", rid=rid, activity=r["activity_id"], person=r["person_id"], step_id=s["step_id"], start=s["start_time"], end=s["end_time"], err=bool(s.get("has_errors")), tags=t, desc=desc))
rng = random.Random(20261109); clean = sorted(s["sid"] for s in steps if not s["err"]); rng.shuffle(clean); sample = set(clean[:300]); q = []
for s in steps:
    t = s["start"] + 5; k = 0
    while t <= s["end"] + 60:
        q.append(dict(q=f"{s['sid']}@{k}", sid=s["sid"], rid=s["rid"], t=int(math.floor(t)), desc=s["desc"], in300=s["sid"] in sample)); t += 5; k += 1
(HERE / "pod").mkdir(exist_ok=True); (HERE / "pod" / "queries.json").write_text(json.dumps(q), encoding="utf-8"); (HERE / "steps72.json").write_text(json.dumps(steps, ensure_ascii=False), encoding="utf-8")
print("steps", len(steps), "clean", len(clean), "queries", len(q), "in300", sum(x["in300"] for x in q))
