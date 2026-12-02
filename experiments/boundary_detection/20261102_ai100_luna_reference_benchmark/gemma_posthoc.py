"""사후 참고: 저장소 기준 S1(Gemma · KTS, METHOD_NAMES.md egemma_kts_1fps)을 시험 20클립에 고정 설정으로 적용한다.

사전 등록 판정에 쓰지 않는다(34 결정 2026-11-02: 처리 시간 합격선을 이미 못 넘어 서비스 후보가 아니고, 저장소 기준과의 참고 비교용).
- 개발에서 고르지 않는다. 설정은 저장소 고정값: EmbeddingGemma-2 FP32, 이미지 토큰 280, KTS 최소 구간 3초(s1bench kts_boundaries 기본값).
- KTS 계산은 271 코사인 KTS(bench.kts271_peaks), 채점·기준·위쪽 기준·무작위는 bench.py와 같다.
- 입력 차이: 원본 해상도 대신 640px 1fps 프레임(gemma_embed.py 설명).
출력: runs/test_gemma_posthoc/results.json
"""
import json
import pathlib
import sys
import time

import numpy as np

import bench

TAG = "egemma2_280tok_640_1fps_fp32"


def main():
    ap_shared = sys.argv[1] if len(sys.argv) > 1 else str(bench.WS / "shared-data")
    bench.setup(ap_shared)
    bench.FROZEN = json.loads((bench.HERE / "runs" / "ref" / "reference_boundaries.json").read_text(encoding="utf-8"))["clips"]  # 다른 결과와 같은 고정 기준 경계
    vids = bench.split()["test"]
    t0 = time.time()
    rows = {"gemma_kts_m3": {}, "_random": {}, "upper_rr": {}}
    for v in vids:
        n = bench.n_of(v)
        r = bench.ref_peaks(v, n)
        feats = bench.fit_feats(np.load(bench.lab.WORK / "emb" / TAG / f"{v}.npy"), n)
        rows["gemma_kts_m3"][v] = bench.counts(bench.kts271_peaks(feats, n, 3), r)
        rows["_random"][v] = bench.random_counts(v, n, r)
        rows["upper_rr"][v] = bench.counts(bench.peaks(bench.luna_part(v, n, "rr"), n), r)
    table = bench.summarize({"gemma_kts_m3": rows["gemma_kts_m3"]}, rows["_random"], rows["upper_rr"], vids)
    out = bench.HERE / "runs" / "test_gemma_posthoc"
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(status="사후 참고, 사전 등록 판정에 쓰지 않음", clips=len(vids), seconds=round(time.time() - t0, 1),
                embedding=TAG, kts_min_len=3, frozen_ref=True, upper="rr(같은 설정 다시 읽기)", code_commit=bench.git_head(), luna_calls_in_this_script=0)
    (out / "results.json").write_text(json.dumps(dict(meta=meta, table=table), ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", out / "results.json", meta)


if __name__ == "__main__":
    main()
