"""S15P31E109-371 3단계: 클립마다 카메라(머리) 전역 움직임을 잰다. 모델 호출 없음.

방법: 2fps, 폭 320px 흑백 프레임. 이웃 프레임 쌍마다 cv2.phaseCorrelate(Hanning 창)로 전역 평행 이동을 구하고
화면 폭 대비 비율로 바꾼다. 손·음식처럼 일부만 움직이면 전역 이동이 작게, 고개를 돌리면 크게 나온다.
지표:
- shift_med: 0.5초 이동량 중앙값(폭 대비 %)
- big_per_min: 0.5초에 폭의 5% 넘게 움직인 횟수/분 (고개 돌림 횟수)
- still_frac: 0.5초 이동이 폭의 1% 이하인 비율(거의 고정된 시간)
- anchor_frac: 클립 가운데 프레임과 전역 정렬했을 때 겹침(이동량 < 폭 25%) 신뢰도 0.1 이상인 비율(같은 장면을 보는 시간)
출력: camera_motion.json (클립별 값)
"""
import json
import pathlib
import subprocess
import sys

import cv2
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
CLIPS = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_stable/clips")
W, H = 320, 180


def frames(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps=2,scale={W}:{H},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)


def measure(path):
    f = frames(path)
    win = cv2.createHanningWindow((W, H), cv2.CV_32F)
    shifts = []
    for a, b in zip(f[:-1], f[1:]):
        (dx, dy), _ = cv2.phaseCorrelate(a, b, win)
        shifts.append(np.hypot(dx, dy) / W * 100)
    s = np.array(shifts)
    mid = f[len(f) // 2]
    anchor = []
    for a in f:
        (dx, dy), resp = cv2.phaseCorrelate(mid, a, win)
        anchor.append(resp >= 0.1 and np.hypot(dx, dy) / W < 0.25)
    minutes = len(f) / 2 / 60
    return dict(n_frames=int(len(f)), shift_med=round(float(np.median(s)), 3), shift_p90=round(float(np.percentile(s, 90)), 3),
                big_per_min=round(float((s > 5).sum() / minutes), 2), still_frac=round(float((s <= 1).mean()), 3),
                anchor_frac=round(float(np.mean(anchor)), 3))


def main():
    out_path = HERE / "camera_motion.json"
    out = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    for p in sorted(CLIPS.glob("*.mp4")):
        if p.stem in out or p.name.endswith(".bad.mp4"):
            continue
        out[p.stem] = measure(p)
        print(p.stem, out[p.stem], flush=True)
        out_path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(len(out), "clips", file=sys.stderr)


if __name__ == "__main__":
    main()
