"""마디 6-1: 4-15·4-20 모델이 사람 라벨 23편을 읽은 답(이미 저장된 채점 입력)에서 재료 칸이 빈 줄을 동작별로 센다. 모델 호출 없음.
줄 = readings의 한 항목(사진 한 장). 쉬는 동작 = verb가 none·idle·wait·""(조리 손동작이 없다는 뜻으로 쓰인 말).
회사 영상(팀 Dataset 3인칭 16편 중 sha256- 로 시작하는 파일)과 1인칭 7편(P..)으로 나눈다.
python eval_empty.py <출력 json>
"""
import collections, json, pathlib, sys
B = pathlib.Path(__file__).resolve().parent.parent
SRC = {"4-15": B / "20261112_S15P31E109-716_27b_sonnet_distill/runs/20261112_run1/out_b/seq",
       "4-20절반": B / "20261113_S15P31E109-727_27b_bigtrain/runs/20261113_run1/out_half_seq",
       "4-20전부": B / "20261113_S15P31E109-727_27b_bigtrain/runs/20261113_run1/out_full_seq"}
IDLE = {"none", "idle", "wait", "", "rest", "watch"}
R = {}
for m, d in SRC.items():
    if not d.exists():
        R[m] = "폴더 없음"; continue
    agg = collections.defaultdict(collections.Counter)
    for p in sorted(d.glob("*.json")):
        if p.name.startswith("_"):
            continue
        x = json.loads(p.read_text(encoding="utf-8")); g = "3인칭16" if p.name.startswith("sha256-") else "1인칭7"
        for w in x.get("readings") or []:
            v = str(w.get("verb") or "").strip().lower(); e = not str(w.get("object") or "").strip(); idle = v in IDLE
            a = agg[g]; a["rows"] += 1; a["empty"] += e; a["idle"] += idle; a["empty_idle"] += e and idle; a["empty_acting"] += e and not idle
            if e: a["verb:" + v] += 1
    R[m] = {g: dict(rows=a["rows"], empty=round(a["empty"] / a["rows"], 3), idle=round(a["idle"] / a["rows"], 3),
                    empty_among_idle=round(a["empty_idle"] / max(1, a["idle"]), 3), empty_when_acting=round(a["empty_acting"] / max(1, a["rows"] - a["idle"]), 3),
                    share_of_empty_that_is_idle=round(a["empty_idle"] / max(1, a["empty"]), 3),
                    top_empty_verbs=[(k[5:], n) for k, n in a.most_common() if k.startswith("verb:")][:6]) for g, a in agg.items()}
pathlib.Path(sys.argv[1]).write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(R, ensure_ascii=False, indent=1))
