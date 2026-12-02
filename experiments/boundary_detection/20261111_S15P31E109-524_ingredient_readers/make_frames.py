"""구간 대표 사진을 원본 영상(1280x720)에서 뽑아 세 가지 크기로 저장한다. 모델 호출 없음.

python make_frames.py   → frames/<폭>/<클립>/<초:05d>.jpg  (폭 448·896·1280, 같은 원본 장면을 줄인 것)
초 t의 사진은 영상 시각 t+0.5초의 장면이다.
"""
import cv2
from PIL import Image
from common import *

for c in ALL:
    cap = cv2.VideoCapture(str(VID / f"{c}.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS)
    for a, b in segments(c):
        t = rep(a, b)
        if all((FRAMES / str(w) / c / f"{t:05d}.jpg").exists() for w in WIDTHS):
            continue
        cap.set(cv2.CAP_PROP_POS_FRAMES, round((t + 0.5) * fps))
        ok, fr = cap.read()
        assert ok, (c, t)
        im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
        assert im.size == (1280, 720), im.size
        for w, size in WIDTHS.items():
            p = FRAMES / str(w) / c / f"{t:05d}.jpg"; p.parent.mkdir(parents=True, exist_ok=True)
            (im if size == im.size else im.resize(size, Image.LANCZOS)).save(p, quality=90)
    print(c, len(segments(c)), "장", flush=True)
