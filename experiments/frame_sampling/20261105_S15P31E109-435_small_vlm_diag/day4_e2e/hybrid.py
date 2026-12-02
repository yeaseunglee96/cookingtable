"""혼합 경계(탐색, 사전 등록 없음): EG2+KTS 후보 위치에 판독 라벨로 거르기 (S15P31E109-483). 모델 호출 없음.

규칙
  1) EG2+KTS를 분당 D개(12·16)로 촘촘하게 뽑는다(후보).
  2) 후보 b마다, b 앞쪽 가장 가까운 판독 프레임(초 < b)과 뒤쪽 가장 가까운 판독 프레임(초 > b)의 라벨(fine.py key)이 다르면 남긴다.
     비교할 프레임이 실패·빈 라벨이면 그 너머 가장 가까운 유효 프레임을 쓴다. 판독 간격은 3초라 앞뒤 프레임은 최대 6초 떨어진다.
  3) 대조: 같은 클립에서 남은 개수만큼 EG2+KTS를 다시 돌린 결과(같은 수 KTS).
참조·매칭은 fine.py와 같다(F5 Luna 1초 by_d 8, ±2초 일대일). 결과를 보고 규칙을 고치지 않는다. 고치면 새 이름으로 따로 남긴다.

  python day4_e2e/hybrid.py
"""
import json, pathlib, sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fine as F  # noqa: E402
L = F.L


def valid(rows):
    return [(int(r["t"]), F.key(r)) for r in rows if r.get("visibility") != "failed" and (r.get("verb") or r.get("object"))]


def keep(cands, vrows):
    ts = [t for t, _ in vrows]
    out = []
    for b in cands:
        i = np.searchsorted(ts, b)  # ts[i-1] < b <= ts[i]
        if i == 0 or i >= len(ts):
            continue
        if vrows[i - 1][1] != vrows[i][1]:
            out.append(b)
    return out


def main():
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    res = {}
    print("| 경로 | 경계 수(분당) | precision | recall | F1 ±2초 | F1 ±5초 |")
    print("|---|---:|---:|---:|---:|---:|")
    minutes = sum(refs[v]["n"] for v in L.CLIPS) / 60
    for name in ("2b_bf16", "2b_fp8", "27b_bf16", "0.8b_bf16", "luna_r3"):
        for D in (12, 16):
            agg = {k: [0, 0, 0] for k in ("hyb", "same_k")}
            agg5 = {k: [0, 0, 0] for k in ("hyb", "same_k")}
            for v in L.CLIPS:
                feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
                cands = [x - 0.5 for x in L.kts(feats, max(1, round(D * len(feats) / 60)), L.CFG["min_len"])]
                hyb = keep(cands, valid(F.rows_of(name, v)))
                same = [x - 0.5 for x in L.kts(feats, max(1, len(hyb)), L.CFG["min_len"])]
                ref = refs[v]["by_d"]["8"]
                for k, p in (("hyb", hyb), ("same_k", same)):
                    agg[k][0] += L.match(p, ref, 2.0); agg[k][1] += len(p); agg[k][2] += len(ref)
                    agg5[k][0] += L.match(p, ref, 5.0); agg5[k][1] += len(p); agg5[k][2] += len(ref)
            for k in agg:
                P, R, F1 = F.prf(*agg[k]); F5_ = F.prf(*agg5[k])[2]
                nm = f"kts{D}+{name}" if k == "hyb" else f"  같은 수 KTS(대조, {name}·{D})"
                res[f"{name}|{D}|{k}"] = dict(precision=P, recall=R, f1=F1, f1_tol5=F5_, k=agg[k][1], nref=agg[k][2])
                print(f"| {nm} | {agg[k][1]}({agg[k][1]/minutes:.1f}) | {P} | {R} | {F1} | {F5_} |")
    (HERE / "hybrid_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
