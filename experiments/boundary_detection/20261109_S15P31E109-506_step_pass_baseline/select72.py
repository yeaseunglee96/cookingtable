"""CaptainCook4D 72편 선정(모델 호출 없음). 요리 24종 × 3편, 요리마다 오류 있는 녹화 1편 이상. 시드 고정. python select72.py <주석 폴더> <링크 json> → selection72.json"""
import json, pathlib, random, sys, collections
D = pathlib.Path(sys.argv[1]); L = json.load(open(sys.argv[2], encoding="utf-8")); c = json.loads((D / "annotation_json/complete_step_annotations.json").read_text(encoding="utf-8"))
HERE = pathlib.Path(__file__).resolve().parent; rng = random.Random(20261109); by = collections.defaultdict(list)
for rid, r in c.items():
    if L.get(rid, {}).get("gopro_360p") and sum(s.get("start_time", -1) >= 0 for s in r["steps"]) >= 3:
        by[r["activity_id"]].append((rid, any(s.get("has_errors") for s in r["steps"])))
out = []
for a in sorted(by):
    x = sorted(by[a]); rng.shuffle(x); err = [i for i in x if i[1]]; pick = err[:1]; pick += [i for i in x if i not in pick][:2]; out += [dict(recording_id=r, activity_id=a, person_id=c[r]["person_id"], has_error=e, url=L[r]["gopro_360p"]) for r, e in pick]
(HERE / "selection72.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); print(len(out), len(by), sum(x["has_error"] for x in out), len({x["person_id"] for x in out}))
