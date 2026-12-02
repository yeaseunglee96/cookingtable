"""라벨을 읽지 않는 특징 추출: CLIP ViT-B/32 전체 화면 2fps, 움직임 4fps.

  python extract.py            # 시트 15편 전부, 캐시가 있으면 건너뜀
"""
import sys
import time

import cv2
import numpy as np
import torch

from common import CACHE, sheet_videos

FPS_MOTION = 4.0
FPS_CLIP = 2.0
SMALL = 160  # 움직임 계산용 짧은 변 픽셀


def center_mask(h, w):
    m = np.zeros((h, w), bool)
    m[h // 6: h - h // 6, w // 4: w - w // 4] = True  # 화면 가운데(팬 위치) 영역
    return m


def motion_vector(prev, cur, mask):
    d = cv2.absdiff(prev, cur).astype(np.float32)
    flow = cv2.calcOpticalFlowFarneback(prev, cur, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    mag = np.linalg.norm(flow, axis=2)
    out = []
    for m in (np.ones_like(mask), mask, ~mask):
        dm, fm = d[m], mag[m]
        out += [dm.mean(), (dm > 15).mean(), fm.mean(), np.percentile(fm, 90), (fm > 1.0).mean()]
    return np.array(out, np.float32)  # 전체/가운데/바깥 × 5


def run(v, model, proc, dev):
    out = CACHE / f"{v['video_id']}.ownfeat.npz"
    if out.exists():
        return
    t0 = time.time()
    cap = cv2.VideoCapture(str(v["path"]))
    native = cap.get(cv2.CAP_PROP_FPS)
    idx, next_m, next_c = 0, 0.0, 0.0
    prev, mask = None, None
    m_t, m_x, c_t, c_img = [], [], [], []
    while cap.grab():
        t = idx / native
        idx += 1
        want_m, want_c = t + 1e-6 >= next_m, t + 1e-6 >= next_c
        if not (want_m or want_c):
            continue
        ok, img = cap.retrieve()
        if not ok:
            continue
        if want_m:
            h, w = img.shape[:2]
            s = SMALL / min(h, w)
            g = cv2.cvtColor(cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            if mask is None:
                mask = center_mask(*g.shape)
            m_t.append(t)
            m_x.append(motion_vector(prev, g, mask) if prev is not None else np.zeros(15, np.float32))
            prev = g
            next_m += 1 / FPS_MOTION
        if want_c:
            c_t.append(t)
            c_img.append(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            next_c += 1 / FPS_CLIP
    cap.release()
    feats = []
    with torch.no_grad():
        for i in range(0, len(c_img), 64):
            x = proc(images=c_img[i:i + 64], return_tensors="pt")["pixel_values"].to(dev, torch.float16)
            feats.append(model.get_image_features(pixel_values=x).float().cpu().numpy())
    clip = np.concatenate(feats)
    clip /= np.linalg.norm(clip, axis=1, keepdims=True)
    CACHE.mkdir(exist_ok=True)
    np.savez_compressed(out, motion_t=np.array(m_t, np.float32), motion=np.stack(m_x), clip_t=np.array(c_t, np.float32), clip=clip.astype(np.float32))
    print(v["sheet"], v["video_id"], f"{time.time() - t0:.0f}s", len(m_t), len(c_t), flush=True)


def main():
    from transformers import CLIPModel, CLIPProcessor
    dev = "cuda"
    name = "openai/clip-vit-base-patch32"
    model = CLIPModel.from_pretrained(name, torch_dtype=torch.float16).to(dev).eval()
    proc = CLIPProcessor.from_pretrained(name)
    for v in sheet_videos():
        run(v, model, proc, dev)


if __name__ == "__main__":
    sys.exit(main())
