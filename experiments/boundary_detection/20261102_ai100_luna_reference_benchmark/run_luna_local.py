"""369 run_luna.py를 이 PC 경로로 실행한다(369 파일은 고치지 않는다).

- 1fps 640px 원본 프레임은 c0 세션이 만든 공용 자료 shared-data/ai100/frames_1fps_640/<클립>/를 그대로 쓴다
  (369 run_luna와 같은 ffmpeg 필터 fps=1:round=near,scale=640:-2). 프레임 수가 370 120장 판독의 초 수와 다르면 멈춘다.
- 448px로 줄인 사진 등 이 실행이 만드는 중간 파일은 shared-data/ai100_luna_work/에 둔다(c0 폴더를 건드리지 않음).
- 결과는 이 폴더 runs/<실행>/ (labels.json, 호출별 receipt.json 영수증, summary.json).
실행: python run_luna_local.py --run luna_e3_dev --selection selection_dev.json --batch 120 --width 448 --every 3 --prompt prompt_v4f.txt
      (나머지 인자는 369 run_luna.py와 같다)
"""
import json
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
L369 = HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"
WS = HERE.parents[3]
SHARED = pathlib.Path(os.environ.get("BENCH_SHARED", WS / "shared-data"))
sys.path.insert(0, str(L369))
import run_luna as rl  # noqa: E402

rl.REPO = WS / "S15P31E109"
rl.WORK = SHARED / "ai100_luna_work"
FRAMES = SHARED / "ai100" / "frames_1fps_640"
A370 = SHARED / "ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"


def frames_1fps(video_id):
    """c0 완료 표시(_done.json)가 있는 클립만 쓴다. 370 장수와 1장까지 차이는 허용하고 frame_check.jsonl에 남긴다."""
    d = FRAMES / video_id
    while not (d / "_done.json").exists():  # c0가 클립 순서대로 만든다. 완료 표시가 생길 때까지 기다린다(369 run_luna와 같은 방식)
        time.sleep(20)
    files = sorted(d.glob("*.jpg"))
    want = json.loads((A370 / video_id / "summary.json").read_text(encoding="utf-8"))["frames_available"]
    with (HERE / "runs" / "frame_check.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"video": video_id, "frames": len(files), "frames_370": want}) + "\n")
    if abs(len(files) - want) > 1:
        raise RuntimeError(f"{video_id}: 공용 프레임 {len(files)}장, 370 기준 {want}장 — 차이가 1장보다 큼")
    return files


rl.frames_1fps = frames_1fps

if __name__ == "__main__":
    if "--runs-dir" not in sys.argv:
        sys.argv += ["--runs-dir", str(HERE / "runs")]
    sel = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--selection"), None)
    if sel and not pathlib.Path(sel).is_absolute():  # 선정 파일은 이 폴더 기준
        sys.argv[sys.argv.index(sel)] = str(HERE / sel)
    rl.main()
