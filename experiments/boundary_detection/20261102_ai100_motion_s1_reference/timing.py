"""10분 영상 한 편 처리 시간(서비스 조건: 10분 영상을 10분 이하로). 이 PC(RTX 4050 Laptop 6GB) 기준.

AI100 개발 클립 중 600초 이상인 것의 앞 600초를 재부호화 없이 잘라(-c copy) 원본 영상처럼 넣고,
pipeline.process로 1fps 추출 → 4fps 흑백 추출 → 광류·프레임 차이 → CLIP 임베딩 → 특징 → LightGBM 두 모델을 순서대로 잰다.
시험 20클립은 쓰지 않는다. 같은 영상으로 3회 반복(첫 회는 CLIP 모델 적재 포함, 따로 표시).
출력: runs/timing_10min.json
실행: <venv python> timing.py <행위 모델.txt> <대상 모델.txt> [클립id]
"""
from __future__ import annotations

import json
import pathlib
import platform
import shutil
import subprocess
import sys
import tempfile
import time

import lightgbm as lgb

import pipeline as pl
import prep

HERE = pathlib.Path(__file__).resolve().parent
TEST = set(json.loads((HERE.parent / "20261102_S15P31E109-376_luna_call_reduction/selection_ai100_real.json").read_text(encoding="utf-8"))["videos"])


def main():
    ma, mo = lgb.Booster(model_file=sys.argv[1]), lgb.Booster(model_file=sys.argv[2])
    C = prep.clips()
    cid = sys.argv[3] if len(sys.argv) > 3 else max((c["duration_s"], k) for k, c in C.items() if k not in TEST and c["duration_s"] >= 600)[1]
    assert cid not in TEST
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="c0_timing_"))
    src = tmp / "ten_min.mp4"
    subprocess.run([pl.ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-i", str(prep.DATA / C[cid]["video"]), "-t", "600",
                    "-c", "copy", "-an", "-y", str(src)], check=True)
    runs = []
    for k in range(3):
        work = tmp / f"run{k}"
        t0 = time.perf_counter()
        r = pl.process(src, work, (ma, mo))
        r["timing"]["wall_s"] = time.perf_counter() - t0
        runs.append({"run": k, "note": "CLIP 모델 적재 포함" if k == 0 else "", "seconds": r["seconds"],
                     "timing": {a: round(b, 2) for a, b in r["timing"].items()}})
        shutil.rmtree(work)
        print(runs[-1], flush=True)
    import torch
    env = dict(gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else "없음", cpu=platform.processor(),
               python=sys.version.split()[0], torch=torch.__version__, lightgbm=lgb.__version__)
    out = dict(clip=cid, cut="앞 600초, -c copy", env=env, runs=runs,
               verdict_10min=all(x["timing"]["wall_s"] <= 600 for x in runs[1:]))
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / "timing_10min.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(tmp)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
