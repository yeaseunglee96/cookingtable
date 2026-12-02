"""S15P31E109-345: 영상마다 손이 움직이는 작업 영역(ROI)을 1fps 프레임 차이로 찾는다. 모델 호출 없음.

고정 카메라라 움직임이 모이는 곳이 곧 작업 영역이다. 이웃 1fps 프레임(640px)의 회색조 차이가 25를 넘는 픽셀을 영상 전체에서
센 지도(압축 잡음·조명 변화를 빼려고 문턱을 둠)에서, 움직임의 95%를 담는 행·열 범위를 찾고 사방 5% 여유를 둔다.
처음 판(차이 합 90%, 원본 비율 유지)은 잡음 때문에 거의 화면 전체가 잡혀 이렇게 바꿨다. 작업 영역이 가로로 긴 띠라
비율을 맞추면 다시 화면 전체가 되므로 비율은 맞추지 않는다(가로 640px 유지, 세로만 줄여 같은 세부로 픽셀을 줄인다).
결과: roi_boxes.json {clip12: [x0, y0, x1, y1] (cache_frames_1fps 좌표), 면적 비}
실행: python roi_boxes.py
"""
import json
import pathlib

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
KEEP, PAD, THRESH = 0.95, 0.05, 25


def span(profile: np.ndarray, keep: float) -> tuple[int, int]:
    c = np.cumsum(profile) / profile.sum()
    lo = int(np.searchsorted(c, (1 - keep) / 2))
    hi = int(np.searchsorted(c, 1 - (1 - keep) / 2))
    return lo, hi


def main() -> None:
    out = {}
    for c in json.loads((HERE / "selection.json").read_text(encoding="utf-8")):
        k = c["clip_sha256"][:12]
        files = sorted((HERE / "cache_frames_1fps" / k).glob("*.jpg"))
        prev, heat = None, None
        for f in files:
            g = np.asarray(Image.open(f).convert("L"), np.float32)
            if prev is not None:
                d = (np.abs(g - prev) > THRESH).astype(np.float32)
                heat = d if heat is None else heat + d
            prev = g
        h, w = heat.shape
        y0, y1 = span(heat.sum(1), KEEP)
        x0, x1 = span(heat.sum(0), KEEP)
        bw, bh = (x1 - x0) + 2 * PAD * w, (y1 - y0) + 2 * PAD * h
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        bw, bh = min(bw, w), min(bh, h)
        X0 = int(round(min(max(cx - bw / 2, 0), w - bw)))
        Y0 = int(round(min(max(cy - bh / 2, 0), h - bh)))
        box = [X0, Y0, int(round(X0 + bw)), int(round(Y0 + bh))]
        out[k] = {"box": box, "frame_size": [w, h], "area_ratio": round(bw * bh / (w * h), 3)}
        print(k, out[k], flush=True)
    (HERE / "roi_boxes.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
