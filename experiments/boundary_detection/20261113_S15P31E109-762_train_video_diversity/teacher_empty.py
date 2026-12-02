"""마디 6-1: 선생 답(Sonnet 판독 줄)에서 재료 칸이 빈 줄을 클립마다 센다. 모델 호출 없음.
읽는 곳: 4-20 runs/20261113_run1/teacher/, 4-15 runs/20261112_run1/teacher/, 4-19 runs/20261113_run1/teacher_fp/ (클립마다 시작 어긋남 o0·o1·o2 세 파일).
줄 = rows의 한 항목(사진 한 장의 판독). 빈칸 = object가 비었거나 공백. 쉬는 줄 = verb가 none.
python teacher_empty.py <출력 json>
"""
import json, pathlib, sys, collections
ME = pathlib.Path(__file__).resolve().parent; B = ME.parent
SRC = {"4-20": B / "20261113_S15P31E109-727_27b_bigtrain/runs/20261113_run1/teacher",
       "4-15": B / "20261112_S15P31E109-716_27b_sonnet_distill/runs/20261112_run1/teacher",
       "4-19": B / "20261113_S15P31E109-726_27b_distill_firstperson/runs/20261113_run1/teacher_fp"}
out = {}
for src, d in SRC.items():
    for p in sorted(d.glob("*.json")):
        x = json.loads(p.read_text(encoding="utf-8"))
        clip = x.get("clip") or p.stem.rsplit("_o", 1)[0]
        rows = x.get("rows") or []
        r = out.setdefault(clip, dict(clip=clip, source=src, files=0, rows=0, empty=0, none_verb=0, empty_not_none=0))
        r["files"] += 1; r["rows"] += len(rows)
        for w in rows:
            e = not str(w.get("object") or "").strip(); n = str(w.get("verb") or "").strip().lower() in ("none", "")
            r["empty"] += e; r["none_verb"] += n; r["empty_not_none"] += e and not n
pathlib.Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
c = collections.Counter(); 
for r in out.values():
    c[(r["source"], "clips")] += 1; c[(r["source"], "rows")] += r["rows"]; c[(r["source"], "empty")] += r["empty"]; c[(r["source"], "none")] += r["none_verb"]
for s in SRC:
    print(s, c[(s, "clips")], "클립", c[(s, "rows")], "줄", "빈칸", round(c[(s, "empty")] / max(1, c[(s, "rows")]), 3), "쉬는줄", round(c[(s, "none")] / max(1, c[(s, "rows")]), 3))
