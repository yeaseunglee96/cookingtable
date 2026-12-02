"""S15P31E109-345: 작업 영역(손이 움직이는 곳)만 잘라 S1 신호를 다시 뽑는다. 모델 호출(API) 없음, GPU 사용.

화면 전체 CLIP 임베딩으로 학습한 S1이 천장 대비 0.36~0.38에 머물러(5.7), 손 동작 변화를 못 보는 입력이 한계라고 보고 추가했다.
- 4fps 프레임을 가로 640px(원본 비율)로 읽는다.
- 작업 영역: roi_boxes.py와 같은 규칙(이웃 1초 프레임 회색조 차이 > 25인 픽셀 지도에서 움직임 95% 행·열 범위 + 사방 5%)을
  이 4fps 프레임으로 영상마다 계산한다.
- roi_emb: 작업 영역을 잘라 CLIP ViT-B/32로 임베딩(512차원, L2 정규화).
- grid: 작업 영역을 8×4칸으로 나눠 칸마다 이웃 프레임 차이(움직임) 평균. 손이 어느 쪽(도마·싱크대·화구)에 있는지를 본다.
결과: <out>/<clip12>.npz (roi_emb, grid, roi, fps). npz는 git이 무시하므로 이 스크립트로 다시 만든다.
실행(GPU 가상환경): ../../../../tmp/venv-s1-gpu/Scripts/python s1_signals_roi.py --selection selection_heldout2.json --out cache_roi_ho2
"""
import argparse
import json
import pathlib
import subprocess

import imageio_ffmpeg
import numpy as np
import open_clip
import torch
from PIL import Image

from s1_signals import AI100, MODELS

HERE = pathlib.Path(__file__).resolve().parent
KEEP, PAD, THRESH, GX, GY = 0.95, 0.05, 25, 8, 4


def frames(video: pathlib.Path, fps: float, w: int = 640):
    probe = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(video)], capture_output=True, text=True,
                           errors="replace").stderr
    import re
    m = re.search(r", (\d{2,5})x(\d{2,5})[, ]", probe)
    h = int(round(int(m.group(2)) * w / int(m.group(1)) / 2) * 2)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", str(video),
           "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h * 3
    out = []
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        out.append(np.frombuffer(buf, np.uint8).reshape(h, w, 3))
    p.wait()
    return out


def span(profile: np.ndarray) -> tuple[int, int]:
    c = np.cumsum(profile) / max(profile.sum(), 1e-9)
    return int(np.searchsorted(c, (1 - KEEP) / 2)), int(np.searchsorted(c, 1 - (1 - KEEP) / 2))


def roi_of(gray: np.ndarray, fps: int) -> list[int]:
    sub = gray[::int(fps)]
    moving = np.zeros(gray.shape[1:])
    for i in range(1, len(sub)):
        moving += np.abs(sub[i].astype(np.int16) - sub[i - 1]) > THRESH
    h, w = moving.shape
    y0, y1 = span(moving.sum(1))
    x0, x1 = span(moving.sum(0))
    py, px = int(PAD * h), int(PAD * w)
    return [max(0, x0 - px), max(0, y0 - py), min(w, x1 + px + 1), min(h, y1 + py + 1)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=4.0)
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--out", default="cache_roi")
    a = ap.parse_args()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    name, tag = MODELS["clip-b32"]
    model, _, pre = open_clip.create_model_and_transforms(name, pretrained=tag, device=dev)
    model.eval()
    out_dir = HERE / a.out
    out_dir.mkdir(exist_ok=True)
    for c in json.loads((HERE / a.selection).read_text(encoding="utf-8")):
        k = c["clip_sha256"][:12]
        imgs = frames(AI100 / c["video"], a.fps)
        gray = np.stack([np.asarray(Image.fromarray(im).convert("L")) for im in imgs])
        x0, y0, x1, y1 = roi_of(gray, int(a.fps))
        crops = [im[y0:y1, x0:x1] for im in imgs]
        embs = []
        with torch.no_grad():
            for i in range(0, len(crops), 128):
                x = torch.stack([pre(Image.fromarray(im)) for im in crops[i:i + 128]]).to(dev)
                embs.append(torch.nn.functional.normalize(model.encode_image(x).float(), dim=-1).cpu().numpy())
        g = gray[:, y0:y1, x0:x1]
        hh, ww = g.shape[1] // GY, g.shape[2] // GX
        grid = np.zeros((len(g), GY * GX), np.float32)
        for i in range(1, len(g)):
            d = np.abs(g[i, :hh * GY, :ww * GX].astype(np.int16) - g[i - 1, :hh * GY, :ww * GX])
            grid[i] = d.reshape(GY, hh, GX, ww).mean(axis=(1, 3)).ravel()
        np.savez_compressed(out_dir / f"{k}.npz", roi_emb=np.concatenate(embs), grid=grid, roi=np.array([x0, y0, x1, y1]),
                            fps=a.fps, model=f"open_clip {name} {tag}")
        print(k, len(imgs), [x0, y0, x1, y1], gray.shape[1:], flush=True)


if __name__ == "__main__":
    main()
