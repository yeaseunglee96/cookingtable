"""S15P31E109-345: 시험 영상 10편에서 S1 신호를 같은 조건으로 뽑는다. 모델 호출(API) 없음, GPU 사용.

- 4fps 프레임(가로 224px로 줄인 RGB)을 ffmpeg 파이프로 읽는다.
- CLIP ViT-B/32(open_clip laion2b_s34b_b79k) 이미지 임베딩(512차원, L2 정규화).
- 픽셀 차분: 64x36 회색조로 줄인 프레임의 이웃 프레임 평균 절대 차이(모델 없는 기준 신호).
결과: cache_signals/<clip12>.npz (t, emb, pix). 실험 폴더의 npz는 git이 무시하므로 이 스크립트로 다시 만든다.
실행(GPU 가상환경): ../../../../tmp/venv-s1-gpu/Scripts/python s1_signals.py [--fps 4]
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

HERE = pathlib.Path(__file__).resolve().parent
AI100 = HERE.parents[2] / "data/ai_training_100_20261021"
W, H = 224, 224
# 사후 추가(KTS 임베딩 비교). 가중치만 내려받는 open_clip 모델만 쓴다.
MODELS = {"clip-b32": ("ViT-B-32", "laion2b_s34b_b79k"), "clip-l14": ("ViT-L-14", "openai")}


def frames(video: pathlib.Path, fps: float):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", str(video),
           "-vf", f"fps={fps},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = W * H * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    p.wait()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=4.0)
    ap.add_argument("--model", default="clip-b32", choices=sorted(MODELS))
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--out", help="결과 폴더(기본: cache_signals 또는 cache_signals_<model>)")
    a = ap.parse_args()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    name, tag = MODELS[a.model]
    model, _, pre = open_clip.create_model_and_transforms(name, pretrained=tag, device=dev)
    model.eval()
    # 기본값(처음 쓴 CLIP ViT-B/32)은 cache_signals/, 다른 모델은 cache_signals_<model>/에 저장한다.
    out_dir = HERE / (a.out or ("cache_signals" if a.model == "clip-b32" else f"cache_signals_{a.model}"))
    out_dir.mkdir(exist_ok=True)
    for c in json.loads((HERE / a.selection).read_text(encoding="utf-8")):
        imgs = list(frames(AI100 / c["video"], a.fps))
        embs = []
        with torch.no_grad():
            for k in range(0, len(imgs), 128):
                x = torch.stack([pre(Image.fromarray(im)) for im in imgs[k:k + 128]]).to(dev)
                e = model.encode_image(x).float()
                embs.append(torch.nn.functional.normalize(e, dim=-1).cpu().numpy())
        emb = np.concatenate(embs)
        gray = np.stack([np.asarray(Image.fromarray(im).convert("L").resize((64, 36)), np.float32) for im in imgs])
        pix = np.r_[0, np.abs(np.diff(gray, axis=0)).mean(axis=(1, 2))]
        t = np.arange(len(imgs)) / a.fps
        np.savez_compressed(out_dir / f"{c['clip_sha256'][:12]}.npz", t=t, emb=emb, pix=pix, fps=a.fps,
                            model=f"open_clip {name} {tag}")
        print(c["clip_sha256"][:12], len(imgs), emb.shape, flush=True)


if __name__ == "__main__":
    main()
