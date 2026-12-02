"""전체 파이프라인 비교 1단계: 판독만으로 자세한 경계를 만들고 채점한다 (S15P31E109-480). 모델 호출 없음.

경로(같은 개발 10클립, 402 CLIPS와 같음)
  - eg2_kts_d8 : 현재 파이프라인의 자세히 층. EmbeddingGemma 1초 임베딩 + KTS 분당 8개(402 2판 아래에서 위로)
  - read_<모델> : 3초 판독(8장 창)에서 이웃 프레임의 (verb, object)가 바뀌는 곳을 경계로 본다.
      규칙(판독을 보기 전에 정함): 소문자·앞뒤 공백 정리·끝의 s/ing/ed 제거(겹자음 처리) 뒤 비교.
      failed 프레임은 앞 프레임 라벨을 이어 쓴다. 경계 시각 = 바뀐 프레임 초 − 0.5(402 dense.py와 같은 관례).
      모델: luna_r3(402 4판 Luna 3초 판독), 0.8B·2B·27B BF16, 2B FP8(435 2일차 캐시)
참조: F5 Luna 1초 판독 기준 경계(by_d '8' 자세히, '2' 듬성). 사람 검수 아님(AI100 AI 참조 정책). Luna 경로는 참조와 같은 모델이라 유리하다.
지표: ±2초(주)·±5초 일대일 매칭 precision·recall·F1, 경계 수, 같은 개수 무작위 F1

  python day4_e2e/fine.py
"""
from __future__ import annotations

import json
import pathlib
import random
import re
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
EXP = HERE.parent
WS = pathlib.Path("C:/Users/SSAFY/Desktop/robotable_hj_workspace")
L402 = WS / "S15P31E109-402-loop/experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop"
F5 = WS / "S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark"
MERGED = EXP / "day2_quant/runs/merged"
sys.path.insert(0, str(L402))
import loop as L  # noqa: E402  402의 KTS·임베딩 경로·매칭을 그대로 쓴다

READS = {"luna_r3": None, "0.8b_bf16": "08b_bf16", "2b_bf16": "2b_bf16", "2b_fp8": "2b_fp8", "27b_bf16": "27b_bf16"}


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            w = w[: -len(suf)]
            if suf in ("ing", "ed") and len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
                w = w[:-1]
            return w
    return w


def key(r):
    f = lambda x: " ".join(stem(t) for t in re.sub(r"\s+", " ", str(x or "").strip().lower()).split())
    return (f(r.get("verb")), f(r.get("object")))


def rows_of(name, v):
    if name == "luna_r3":
        return json.loads((L402 / "runs/dev10_v4_read3" / v / "labels.json").read_text(encoding="utf-8"))
    rows = []
    for line in (MERGED / READS[name] / "outputs.jsonl").read_text(encoding="utf-8").splitlines():
        o = json.loads(line)
        if o["clip"] == v:
            rows += o["rows"]
    return sorted(rows, key=lambda r: r["t"])


def change_points(rows):
    out, prev = [], None
    for r in rows:
        if r.get("visibility") == "failed" or not (r.get("verb") or r.get("object")):
            continue  # 실패 프레임은 앞 라벨을 이어 쓴다
        k = key(r)
        if prev is not None and k != prev:
            out.append(int(r["t"]) - 0.5)
        prev = k
    return out


def prf(tp, k, nr):
    p = tp / k if k else 0.0
    r = tp / nr if nr else 0.0
    return round(p, 4), round(r, 4), round(2 * tp / (k + nr), 4) if k + nr else 0.0


def main():
    refs = json.loads((F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    preds = {}
    for v in L.CLIPS:
        feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
        p = {"eg2_kts_d8": [x - 0.5 for x in L.kts(feats, max(1, round(8 * len(feats) / 60)), L.CFG["min_len"])],
             "eg2_kts_d2": [x - 0.5 for x in L.kts(feats, max(1, round(2 * len(feats) / 60)), L.CFG["min_len"])]}
        for name in READS:
            p[f"read_{name}"] = change_points(rows_of(name, v))
            # 공정 비교: 같은 클립에서 판독과 같은 경계 수로 KTS를 돌린다(경계 수 차이가 F1을 좌우하지 않게)
            p[f"eg2_kts_same_k_{name}"] = [x - 0.5 for x in L.kts(feats, max(1, len(p[f"read_{name}"])), L.CFG["min_len"])]
        preds[v] = p
    table = {}
    for name in preds[L.CLIPS[0]]:
        for dd in ("8", "2"):
            for tol in (2.0, 5.0):
                tp = k = nr = 0
                rnd = 0.0
                for v in L.CLIPS:
                    ref, n, pr = refs[v]["by_d"][dd], refs[v]["n"], preds[v][name]
                    tp += L.match(pr, ref, tol); k += len(pr); nr += len(ref)
                    rng = random.Random(f"435-e2e|{v}|{dd}|{tol}|{len(pr)}")
                    rnd += np.mean([L.match(sorted(rng.uniform(1, n - 1) for _ in pr), ref, tol) for _ in range(100)])
                P, R, F = prf(tp, k, nr)
                table[f"{name}|d{dd}|tol{int(tol)}"] = dict(precision=P, recall=R, f1=F, k=k, nref=nr, tp=tp,
                                                             rand_f1=round(2 * rnd / (k + nr), 4) if k + nr else 0.0)
    minutes = sum(refs[v]["n"] for v in L.CLIPS) / 60
    out = dict(clips=L.CLIPS, minutes=round(minutes, 1), table=table)
    (HERE / "fine_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"10클립 {minutes:.1f}분")
    print("| 경로 | 참조 | 경계 수(분당) | precision | recall | F1 ±2초 | 무작위 F1 | F1 ±5초 |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for name in preds[L.CLIPS[0]]:
        for dd in ("8", "2"):
            a, b = table[f"{name}|d{dd}|tol2"], table[f"{name}|d{dd}|tol5"]
            print(f"| {name} | d{dd} | {a['k']}({a['k']/minutes:.1f}) | {a['precision']} | {a['recall']} | {a['f1']} | {a['rand_f1']} | {b['f1']} |")


if __name__ == "__main__":
    main()
