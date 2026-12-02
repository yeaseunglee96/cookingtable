"""캐시 재채점(탐색 지표, 등록 지표 아님): 글자 일치와 '단어 원형 일치'(활용형·복수형만 묶음)를 나란히 센다. 모델 호출 없음.
뜻이 같은 다른 단어(stir/mix)는 묶지 않는다. 그건 채점기 검증 뒤에 한다.

  python day3_scorer/rescore_stem.py
"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from make_calib_cards import MERGED, norm, stem  # noqa: E402

PAIRS = [("2b_bf16_p1", "2b_bf16_rep_p1", "잡음 바닥 2B(같은 Pod)"), ("2b_bf16_p2", "2b_bf16", "잡음 바닥 2B(다른 Pod)"),
         ("2b_bf16", "2b_fp8", "2B FP8"), ("2b_bf16", "2b_w4a16", "2B W4A16"), ("27b_bf16", "27b_fp8", "27B FP8"),
         ("27b_bf16", "27b_int4", "27B Int4"), ("27b_bf16", "2b_bf16_p2", "2B 대 27B")]


def load(t):
    return {(o["clip"], o["t0"]): o for o in map(json.loads, (MERGED / t / "outputs.jsonl").read_text(encoding="utf-8").splitlines())}


def st(x):
    return " ".join(stem(w) for w in norm(x).split())


rows = []
for a, b, name in PAIRS:
    A, B = load(a), load(b)
    n = 0
    hit = {k: 0 for k in ("exact_all3", "stem_all3", "exact_verb", "stem_verb", "exact_object", "stem_object", "exact_state", "stem_state")}
    for k in A.keys() & B.keys():
        for x, y in zip(A[k]["rows"], B[k]["rows"]):
            n += 1
            ex = {f: norm(x[f]) == norm(y[f]) for f in ("verb", "object", "state")}
            sm = {f: st(x[f]) == st(y[f]) for f in ("verb", "object", "state")}
            hit["exact_all3"] += all(ex.values()); hit["stem_all3"] += all(sm.values())
            for f in ex:
                hit[f"exact_{f}"] += ex[f]; hit[f"stem_{f}"] += sm[f]
    rows.append(dict(pair=name, base=a, target=b, frames=n, **{k: round(v / n, 3) for k, v in hit.items()}))
out = pathlib.Path(__file__).resolve().parent / "calib" / "rescore_stem.json"
out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print("| 비교 | 세 칸 글자 | 세 칸 원형 | verb 글자→원형 | object 글자→원형 | state 글자→원형 |")
print("|---|---:|---:|---|---|---|")
for r in rows:
    print(f"| {r['pair']} | {r['exact_all3']} | {r['stem_all3']} | {r['exact_verb']}→{r['stem_verb']} | {r['exact_object']}→{r['stem_object']} | {r['exact_state']}→{r['stem_state']} |")
