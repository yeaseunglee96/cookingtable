"""라벨을 읽지 않는 행동 특징: Kinetics-400 사전학습 X3D-S(로컬 torch hub 캐시), 1초마다 2.6초 창.

  PYTHONPATH=stubs python extract_x3d.py

창: t초 중심, 5fps 13프레임(t-1.2 ~ t+1.2초), 짧은 변 182 후 가운데 182×182, 평균 0.45 표준편차 0.225.
저장: cache/<video_id>.x3d.npz  feat(2048, ReLU 뒤 평균) · logits(400)
"""
import time

import cv2
import numpy as np
import torch

from common import CACHE, sheet_videos

HUB = "C:/Users/SSAFY/.cache/torch/hub/facebookresearch_pytorchvideo_main"
FPS, SIDE, N = 5.0, 182, 13


def decode(path):
    cap = cv2.VideoCapture(str(path))
    native = cap.get(cv2.CAP_PROP_FPS)
    idx, nxt, frames = 0, 0.0, []
    while cap.grab():
        t = idx / native
        idx += 1
        if t + 1e-6 < nxt:
            continue
        ok, img = cap.retrieve()
        if not ok:
            continue
        h, w = img.shape[:2]
        s = SIDE / min(h, w)
        img = cv2.resize(img, (max(SIDE, round(w * s)), max(SIDE, round(h * s))), interpolation=cv2.INTER_AREA)
        y0, x0 = (img.shape[0] - SIDE) // 2, (img.shape[1] - SIDE) // 2
        frames.append(cv2.cvtColor(img[y0:y0 + SIDE, x0:x0 + SIDE], cv2.COLOR_BGR2RGB))
        nxt += 1 / FPS
    cap.release()
    return np.stack(frames)


def main():
    dev = "cuda"
    model = torch.hub.load(HUB, "x3d_s", source="local", pretrained=True).eval().to(dev)
    feats = {}
    model.blocks[-1].pool.register_forward_hook(lambda m, i, o: feats.__setitem__("f", o.mean((2, 3, 4))))
    mean = torch.tensor(0.45, device=dev); std = torch.tensor(0.225, device=dev)
    for v in sheet_videos():
        out = CACHE / f"{v['video_id']}.x3d.npz"
        if out.exists():
            continue
        t0 = time.time()
        fr = decode(v["path"])
        n_sec = int(np.floor(v["duration_s"]))
        F, L = [], []
        with torch.no_grad():
            for s in range(0, n_sec, 32):
                clips = []
                for t in range(s, min(s + 32, n_sec)):
                    idx = np.clip(np.round((t + 0.5) * FPS + np.arange(N) - N // 2).astype(int), 0, len(fr) - 1)
                    clips.append(fr[idx])
                x = torch.from_numpy(np.stack(clips)).to(dev).permute(0, 4, 1, 2, 3).float() / 255
                logit = model((x - mean) / std)
                F.append(feats["f"].cpu().numpy()); L.append(logit.cpu().numpy())
        np.savez_compressed(out, feat=np.concatenate(F).astype(np.float32), logits=np.concatenate(L).astype(np.float32))
        print(v["sheet"], len(fr), n_sec, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
