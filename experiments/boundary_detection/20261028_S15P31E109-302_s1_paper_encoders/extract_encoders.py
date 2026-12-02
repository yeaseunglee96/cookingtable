"""논문 기반 인코더 특징 추출(라벨을 읽지 않음, 모델 API 호출 없음). 결과: cache/<key>/<encoder>.npz (n초, D)

  python extract_encoders.py siglip2 pecore vjepa2 [--only key ...]

siglip2 : google/siglip2-so400m-patch14-384, 1fps 전체 프레임, 처리기 기본(384×384 리사이즈)
pecore  : timm vit_pe_core_large_patch14_336.fb, 1fps 전체 프레임, timm 기본 변환(리사이즈+중앙 자르기 336)
vjepa2  : facebook/vjepa2-vitl-fpc64-256, 초마다 그 초를 가운데에 둔 4초 창(4fps 16장, IVN 추출과 같은 위치),
          짧은 변 256 + 중앙 256, 마지막 층 토큰 평균
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FAM = HERE.parent / "20261028_S15P31E109-301_s1_method_families"
sys.path.insert(0, str(FAM))
from common import videos  # noqa: E402

CACHE = HERE / "cache"
MODELS = {"siglip2": "google/siglip2-so400m-patch14-384", "pecore": "vit_pe_core_large_patch14_336.fb",
          "vjepa2": "facebook/vjepa2-vitl-fpc64-256"}


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def frames(path, fps, w, h, vf):
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-threads", "4", "-i", str(path), "-an", "-sn",
           "-vf", f"fps={fps},{vf}", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10**7)
    n = w * h * 3
    out = []
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        out.append(np.frombuffer(b, np.uint8).reshape(h, w, 3))
    p.wait()
    return np.stack(out)


def size_384(v):
    import cv2
    cap = cv2.VideoCapture(str(v["path"]))
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    if H <= W:
        return round(W * 384 / H / 2) * 2, 384
    return 384, round(H * 384 / W / 2) * 2


def run_image(enc, vs):
    import torch
    from PIL import Image
    if enc == "siglip2":
        from transformers import AutoModel, AutoProcessor
        model = AutoModel.from_pretrained(MODELS[enc], torch_dtype=torch.float16).cuda().eval()
        proc = AutoProcessor.from_pretrained(MODELS[enc])

        def embed(imgs):
            px = proc(images=imgs, return_tensors="pt")["pixel_values"].cuda().half()
            return model.get_image_features(pixel_values=px).float()
    else:
        import timm
        model = timm.create_model(MODELS[enc], pretrained=True).cuda().half().eval()
        cfg = timm.data.resolve_data_config({}, model=model)
        tf = timm.data.create_transform(**cfg)

        def embed(imgs):
            x = torch.stack([tf(i) for i in imgs]).cuda().half()
            return model(x).float()
    for v in vs:
        out = CACHE / v["key"] / f"{enc}.npz"
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        w, h = size_384(v)
        fr = frames(v["path"], 1, w, h, f"scale={w}:{h}")
        feats = []
        with torch.inference_mode():
            for i in range(0, len(fr), 32):
                feats.append(embed([Image.fromarray(f) for f in fr[i:i + 32]]).cpu().numpy())
        x = np.concatenate(feats).astype(np.float32)
        np.savez_compressed(out, x=x, timestamps=np.arange(len(x), dtype=np.float32), model=MODELS[enc])
        log(enc, v["key"], len(x), time.time() - t0)


def run_vjepa2(vs):
    import torch
    from transformers import AutoModel
    model = AutoModel.from_pretrained(MODELS["vjepa2"], torch_dtype=torch.float16).cuda().eval()
    mean = torch.tensor([0.485, 0.456, 0.406], device="cuda").view(1, 1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device="cuda").view(1, 1, 3, 1, 1)
    WIN = 16
    for v in vs:
        out = CACHE / v["key"] / "vjepa2.npz"
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        fr = frames(v["path"], 4, 256, 256, "scale=256:256:force_original_aspect_ratio=increase,crop=256:256")
        n1 = len(fr) // 4
        feats = np.zeros((n1, 1024), np.float32)
        with torch.inference_mode():
            for b in range(0, n1, 4):
                ts = list(range(b, min(b + 4, n1)))
                idx = np.clip(np.array([[4 * t - 8 + j for j in range(WIN)] for t in ts]), 0, len(fr) - 1)
                x = torch.from_numpy(fr[idx]).cuda().permute(0, 1, 4, 2, 3).half() / 255.  # B,T,C,H,W
                x = (x - mean) / std
                hs = model(pixel_values_videos=x, skip_predictor=True).last_hidden_state
                feats[b:b + len(ts)] = hs.float().mean(1).cpu().numpy()
        np.savez_compressed(out, x=feats, timestamps=np.arange(n1, dtype=np.float32), model=MODELS["vjepa2"])
        log("vjepa2", v["key"], n1, time.time() - t0)


def log(enc, key, n, sec):
    line = json.dumps({"encoder": enc, "key": key, "seconds_of_video": n, "wall_s": round(sec, 1)})
    print(line, flush=True)
    with open(HERE / "runs" / "extract_log.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("encoders", nargs="+", choices=list(MODELS))
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    vs = sorted(videos().values(), key=lambda v: v["key"])
    if a.only:
        vs = [v for v in vs if v["key"] in a.only]
    (HERE / "runs").mkdir(exist_ok=True)
    for enc in a.encoders:
        run_vjepa2(vs) if enc == "vjepa2" else run_image(enc, vs)


if __name__ == "__main__":
    main()
