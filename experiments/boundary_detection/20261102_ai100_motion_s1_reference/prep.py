"""AI100 129클립 → 공용 자료(shared-data/ai100, 저장소 밖). 두 세션(c0 움직임 S1, f5 벤치마크 본체)이 같이 쓴다.

만드는 것(클립 id = "ai100-" + clip_sha256 앞 12자, 369 selection_ai100.json과 같음):
- frames_1fps_640/<id>/%05d.jpg   : 1fps 640px(369 run_luna와 같은 ffmpeg 필터, n번 = n초)
- emb/ViT-B-16_laion2b_s34b_b88k/<id>.npy : CLIP B/16 정규화 임베딩 [n, 512] (375 demo_ai100.ensure_emb와 같음)
- frames_4fps_320g/<id>/%05d.jpg : 4fps 320px 흑백(375 refetch_4fps와 같은 필터, n번 = n/4초)
- motion4/<id>.npy               : 375 motion.features [n, 27]
- timing/<id>.json                : 단계별 벽시계 시간(초), 영상 길이
입력: S15P31E109/data/ai_training_100_20261021/clips/<sha>/video.mp4 (LFS로 받은 실제 파일). 회사 정답 시트(labels.ai.csv 등)는 읽지 않는다.

실행: <venv python> prep.py [--stage=1fps|4fps] [클립id ...]   (인자 없으면 129개 전부, 이미 있는 단계는 건너뜀)
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

import numpy as np

import pipeline as pl

WS = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace")
REPO = WS / "S15P31E109"
DATA = REPO / "data/ai_training_100_20261021"
OUT = WS / "shared-data/ai100"
EMB = OUT / "emb/ViT-B-16_laion2b_s34b_b88k"


def clips() -> dict[str, dict]:
    m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    return {"ai100-" + c["clip_sha256"][:12]: c for c in m["clips"]}


def one(cid: str, c: dict, stage: str = "all") -> dict:
    src = DATA / c["video"]
    if src.stat().st_size < 1000:
        raise SystemExit(f"{cid}: LFS 포인터뿐입니다(받기 전): {src}")
    tp = OUT / "timing" / f"{cid}.json"
    T = {"duration_s": c["duration_s"]}  # 이번 호출에서 잰 값만 담고, 저장할 때 파일의 다른 단계 값과 합친다
    f1, f4 = OUT / "frames_1fps_640" / cid, OUT / "frames_4fps_320g" / cid
    if stage in ("all", "1fps") and not (f1 / "_done.json").exists():
        t = time.perf_counter(); n = pl.extract(src, f1, "1fps"); T["extract_1fps_s"] = time.perf_counter() - t
        (f1 / "_done.json").write_text(json.dumps({"frames": n}))
    if stage in ("all", "4fps") and not (f4 / "_done.json").exists():
        t = time.perf_counter(); n = pl.extract(src, f4, "4fps"); T["extract_4fps_s"] = time.perf_counter() - t
        (f4 / "_done.json").write_text(json.dumps({"frames": n}))
    ep = EMB / f"{cid}.npy"
    if stage in ("all", "1fps") and not ep.exists():
        t = time.perf_counter(); e = pl.clip_embed(f1); T["clip_embed_s"] = time.perf_counter() - t
        EMB.mkdir(parents=True, exist_ok=True); np.save(ep, e)
    mp = OUT / "motion4" / f"{cid}.npy"
    if stage in ("all", "4fps") and not mp.exists():
        t = time.perf_counter(); mf = pl.motion_features(f4); T["optical_flow_s"] = time.perf_counter() - t
        mp.parent.mkdir(parents=True, exist_ok=True); np.save(mp, mf)
    tp.parent.mkdir(parents=True, exist_ok=True)
    if tp.exists():  # 두 단계가 따로 돌므로 파일의 다른 단계 값을 보존한다
        T = {**json.loads(tp.read_text(encoding="utf-8")), **T}
    tp.write_text(json.dumps(T, indent=1), encoding="utf-8")
    return T


def main():
    C = clips()
    args = sys.argv[1:]
    stage = args.pop(0).split("=")[1] if args and args[0].startswith("--stage=") else "all"
    ids = args or sorted(C)
    for i, cid in enumerate(ids):
        T = one(cid, C[cid], stage)
        print(i + 1, len(ids), cid, {k: round(v, 1) for k, v in T.items()}, flush=True)


if __name__ == "__main__":
    main()
