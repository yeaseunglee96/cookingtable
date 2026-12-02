"""이 폴더의 Gemma 추출기와 s1bench 저장 특징(-302 기준, FP32 Robotable 래퍼)이 같은 벡터를 내는지 A 영상으로 확인.

  python parity_gemma.py [--key 03c4...] [--seconds 60]   # → runs/parity_gemma.json (프레임별 코사인)
"""
from __future__ import annotations

import argparse
import json

import numpy as np

import extract_ai100 as E
from ai100 import HERE, MEDIA_ROOT, ROOT

MEDIA_REPO = MEDIA_ROOT.parents[1]

S1B_FEAT = ROOT / "experiments/boundary_detection/20261020_s1bench_unified/runs/20261019_unified/features"


def main(a):
    import csv
    with open(ROOT / "Dataset/manifest.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    r = next(x for x in rows if x["video_id"].startswith(f"sha256-{a.key}")) if a.key else rows[0]
    ref = np.load(S1B_FEAT / f"{r['video_id']}.egemma2_280tok_full_1fps_fp32.npz")["frames"].astype(np.float64)
    E.CAP = float(a.seconds)
    v = dict(key="parity", path=MEDIA_REPO / r["path"])  # 작업 트리의 영상은 LFS 포인터라 메인 트리 원본을 읽는다
    assert v["path"].stat().st_size > 10000
    tmp = HERE / "cache" / "_parity"
    old = E.CACHE
    E.CACHE = tmp
    try:
        E.RUNS.mkdir(exist_ok=True)
        E.run_gemma([v])
        x = np.load(tmp / "parity" / "gemma.npz")["x"].astype(np.float64)
    finally:
        E.CACHE = old
    n = min(len(x), len(ref))
    cos = np.sum(x[:n] * ref[:n], 1) / np.linalg.norm(x[:n], axis=1) / np.linalg.norm(ref[:n], axis=1)
    res = dict(video_id=r["video_id"], seconds=n, rows_new=len(x), rows_ref_prefix=n, cos_min=float(cos.min()),
               cos_median=float(np.median(cos)), cos_mean=float(cos.mean()),
               note="새 추출: ST 공식 구현 BF16, 기준: s1bench Robotable 래퍼 FP32. 같은 프레임 표본(fps=4, 4장마다 1장)")
    (HERE / "runs" / "parity_gemma.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(res)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--key")
    ap.add_argument("--seconds", type=int, default=60)
    main(ap.parse_args())
