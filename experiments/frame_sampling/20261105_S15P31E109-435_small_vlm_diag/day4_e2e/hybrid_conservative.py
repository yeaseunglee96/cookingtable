"""보수적 혼합 진단 (S15P31E109-483, Codex 검토 반영. 휴리스틱이며 신뢰도 교정 전이라 '고신뢰 필터'라고 부르지 않는다). 모델 호출 없음.

EG2+KTS 후보(분당 8·12·16, 미리 고정)를 기본으로 모두 남기고, 아래를 모두 만족할 때만 지운다.
  - 후보 바로 앞·뒤 판독 프레임이 각각 후보에서 3초 이내(사이에 다른 판독 프레임이 없음)
  - 두 프레임 모두 visibility = observed, 형식 실패·빈 라벨 아님
  - 두 프레임의 (verb, object) 원형이 같음
그 밖(실패·not_visible·uncertain·멀리 떨어진 표본·라벨 다름)은 남긴다.
보고: 필터 없는 EG2, 필터 뒤, 같은 수 EG2(대조)의 P·R·F1, 지운 후보 중 참조와 맞던 것(참경계 손실)과 아니던 것(오경계 제거)의 수.

  python day4_e2e/hybrid_conservative.py
"""
import json, pathlib, sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fine as F  # noqa: E402
L = F.L


def drop_ok(b, rows_by_t):
    before = max((t for t in rows_by_t if t < b), default=None)
    after = min((t for t in rows_by_t if t > b), default=None)
    if before is None or after is None or b - before > 3 or after - b > 3:
        return False
    x, y = rows_by_t[before], rows_by_t[after]
    for r in (x, y):
        if r.get("visibility") != "observed" or not (r.get("verb") or r.get("object")):
            return False
    return F.key(x) == F.key(y)


def matched_set(pred, ref, tol=2.0):
    """일대일 매칭에서 참조와 짝지어진 예측의 집합(match와 같은 탐욕 순서)."""
    p, r = sorted(pred), sorted(ref)
    i = j = 0; hit = set()
    while i < len(p) and j < len(r):
        if p[i] < r[j] - tol: i += 1
        elif r[j] < p[i] - tol: j += 1
        else: hit.add(p[i]); i += 1; j += 1
    return hit


def main():
    refs = json.loads((F.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    minutes = sum(refs[v]["n"] for v in L.CLIPS) / 60
    res = {}
    print("| 판독·밀도 | 경로 | 경계 수(분당) | precision | recall | F1 ±2초 | 지운 후보: 참경계·오경계 |")
    print("|---|---|---:|---:|---:|---:|---|")
    for name in ("2b_bf16", "27b_bf16", "luna_r3"):
        for D in (8, 12, 16):
            agg = {k: [0, 0, 0] for k in ("raw", "filt", "same")}
            lost_true = removed_false = 0
            for v in L.CLIPS:
                feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
                ref = refs[v]["by_d"]["8"]
                cands = [x - 0.5 for x in L.kts(feats, max(1, round(D * len(feats) / 60)), L.CFG["min_len"])]
                rows_by_t = {int(r["t"]): r for r in F.rows_of(name, v)}
                filt = [b for b in cands if not drop_ok(b, rows_by_t)]
                gone = set(cands) - set(filt)
                hit = matched_set(cands, ref)
                lost_true += len(gone & hit); removed_false += len(gone - hit)
                same = [x - 0.5 for x in L.kts(feats, max(1, len(filt)), L.CFG["min_len"])]
                for kk, p in (("raw", cands), ("filt", filt), ("same", same)):
                    agg[kk][0] += L.match(p, ref, 2.0); agg[kk][1] += len(p); agg[kk][2] += len(ref)
            for kk, label in (("raw", "필터 없는 EG2"), ("filt", "보수적 필터 뒤"), ("same", "같은 수 EG2(대조)")):
                P, R, F1 = F.prf(*agg[kk])
                res[f"{name}|{D}|{kk}"] = dict(precision=P, recall=R, f1=F1, k=agg[kk][1])
                extra = f"{lost_true}·{removed_false}" if kk == "filt" else ""
                print(f"| {name}·분당{D} | {label} | {agg[kk][1]}({agg[kk][1]/minutes:.1f}) | {P} | {R} | {F1} | {extra} |")
            res[f"{name}|{D}|removed"] = dict(lost_true=lost_true, removed_false=removed_false)
    (HERE / "hybrid_conservative.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
