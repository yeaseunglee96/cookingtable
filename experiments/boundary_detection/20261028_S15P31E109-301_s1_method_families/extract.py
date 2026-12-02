"""특징 추출(라벨을 읽지 않음, 모델 API 호출 없음). 결과는 cache/<key>/*.npz.

  python extract.py low  [--jobs 4]   # CPU: 4fps 저수준 신호(광류 기술자·타일 차이·배경차분·피부색·색·선명도)
  python extract.py gpu               # GPU: 2fps YOLO 손·COCO 객체, 1fps CLIP 이미지 임베딩·제로샷 확률
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import CACHE, videos  # noqa: E402

CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def frames(path, fps, size):
    """(w,h) 크기 BGR 프레임을 fps로 내보낸다. size=None 이면 짧은 변 기준 비율 유지 안 함."""
    w, h = size
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-threads", "2", "-i", str(path), "-an", "-sn",
           "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10**7)
    n = w * h * 3
    while True:
        buf = proc.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    proc.wait()


def geometry(v):
    import cv2
    w, h = v["width"], v["height"]
    if not w:
        cap = cv2.VideoCapture(str(v["path"]))
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
    portrait = h > w
    return portrait, ((180, 320) if portrait else (320, 180))


def roi_box(w, h):
    x1, y1, x2, y2 = CFG["decode"]["roi_frac"]  # s1bench 와 같이 세로 영상에도 같은 비율
    return round(x1 * w), round(y1 * h), round(x2 * w), round(y2 * h)


def low_features(v):
    import cv2
    out = CACHE / v["key"] / "low_4hz.npz"
    if out.exists():
        return v["key"], "cached"
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    fcfg = CFG["features"]
    portrait, (w, h) = geometry(v)
    fw, fh = CFG["decode"]["flow_size"]
    if portrait:
        fw, fh = fh, fw
    x1, y1, x2, y2 = roi_box(w, h)
    fx1, fy1, fx2, fy2 = roi_box(fw, fh)
    mog = cv2.createBackgroundSubtractorMOG2(history=fcfg["mog2"]["history"],
                                             varThreshold=fcfg["mog2"]["var_threshold"],
                                             detectShadows=fcfg["mog2"]["shadows"])
    fl = fcfg["flow"]
    yy, xx = np.mgrid[0:fh, 0:fw].astype(np.float32)
    cx, cy = fw / 2, fh / 2
    rx, ry = xx - cx, yy - cy
    rnorm = np.sqrt(rx ** 2 + ry ** 2) + 1e-6
    rows, prev_g, prev_small = [], None, None
    cr, cb = fcfg["skin_ycrcb"]["cr"], fcfg["skin_ycrcb"]["cb"]
    for i, f in enumerate(frames(v["path"], CFG["decode"]["low_fps"], (w, h))):
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(g, (fw, fh), interpolation=cv2.INTER_AREA)
        # 광류 기술자 14d
        if prev_small is not None:
            flow = cv2.calcOpticalFlowFarneback(prev_small, small, None, fl["pyr_scale"], fl["levels"], fl["winsize"],
                                                fl["iterations"], fl["poly_n"], fl["poly_sigma"], 0)
            u, vv = flow[..., 0], flow[..., 1]
            mag = np.sqrt(u ** 2 + vv ** 2)
            moving = mag > fl["moving_px"]
            ang = np.arctan2(vv, u)
            hist = np.bincount(((ang + np.pi) / (2 * np.pi) * fl["dir_bins"]).astype(int).clip(0, fl["dir_bins"] - 1).ravel(),
                               weights=mag.ravel(), minlength=fl["dir_bins"])
            hist = hist / (hist.sum() + 1e-6)
            du = np.gradient(u, axis=1)
            dv = np.gradient(vv, axis=0)
            div = (du + dv)
            curl = np.gradient(vv, axis=1) - np.gradient(u, axis=0)
            m = moving if moving.any() else np.ones_like(moving)
            # 화면 중심 기준 회전(접선 성분): 젓기의 원운동
            tang = (-ry * u + rx * vv) / rnorm
            # 방향 막대 8개 중 7개만 쓴다(합이 1이라 8번째는 종속)
            flow_d = [mag.mean(), np.percentile(mag, 90), moving.mean(), div[m].mean(), np.abs(curl[m]).mean(),
                      curl[m].mean(), tang[m].mean()] + list(hist[:7])
        else:
            flow_d = [0.0] * 14
        # 3×3 타일 차이
        if prev_g is not None:
            d = (cv2.absdiff(g, prev_g) > fcfg["tiles"]["diff_threshold"]).astype(np.float32)
            tiles = [float(p.mean()) for r_ in np.array_split(d, 3, 0) for p in np.array_split(r_, 3, 1)]
        else:
            tiles = [0.0] * 9
        fg = mog.apply(cv2.resize(f, (fw, fh), interpolation=cv2.INTER_AREA))
        fgb = (fg > 0).astype(np.float32)
        fg_d = [fgb.mean(), fgb[fy1:fy2, fx1:fx2].mean()]
        ycc = cv2.cvtColor(f, cv2.COLOR_BGR2YCrCb)
        skin = ((ycc[..., 1] >= cr[0]) & (ycc[..., 1] <= cr[1]) & (ycc[..., 2] >= cb[0]) & (ycc[..., 2] <= cb[1]))
        skin_d = [skin.mean(), skin[y1:y2, x1:x2].mean()]
        lab = cv2.cvtColor(f[y1:y2, x1:x2], cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
        lab_d = list(lab.mean(0)) + list(lab.std(0))
        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        img_d = [np.log1p(cv2.Laplacian(g, cv2.CV_32F).var()), g.mean(), hsv[..., 1].mean()]
        rows.append(flow_d + tiles + fg_d + skin_d + lab_d + img_d)
        prev_g, prev_small = g, small
    arr = np.asarray(rows, np.float32)
    warm = CFG["features"]["mog2"]["warmup_frames"]
    arr[:warm, 23:25] = arr[warm:warm + 1, 23:25] if len(arr) > warm else 0
    names = (["flow_mag_mean", "flow_mag_p90", "flow_moving", "flow_div", "flow_curl_abs", "flow_curl", "flow_tangential"]
             + [f"flow_dir{k}" for k in range(7)] + [f"tile{k}" for k in range(9)] + ["fg_full", "fg_roi", "skin_full", "skin_roi"]
             + ["lab_L", "lab_a", "lab_b", "lab_L_sd", "lab_a_sd", "lab_b_sd", "sharp_log", "bright", "sat"])
    np.savez_compressed(out, x=arr, names=np.array(names), fps=CFG["decode"]["low_fps"])
    (out.parent / "low_4hz.json").write_text(json.dumps({"frames": len(arr), "seconds": round(time.time() - t0, 1),
                                                         "size": [w, h], "flow_size": [fw, fh]}), encoding="utf-8")
    return v["key"], f"{len(arr)} frames {time.time() - t0:.0f}s"


def gpu_features(vs):
    import cv2
    import torch
    from transformers import CLIPModel, CLIPProcessor
    from ultralytics import YOLO
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    hand = YOLO(str(HERE / "weights/hand_yolov8n.pt"))
    coco = YOLO(str(HERE / "weights/yolov8n.pt"))
    cm = CLIPModel.from_pretrained(CFG["features"]["clip"]["model"]).to(dev).eval()
    cp = CLIPProcessor.from_pretrained(CFG["features"]["clip"]["model"])
    prompts = [CFG["features"]["clip"]["template"].format(p) for p in CFG["features"]["clip_prompts"]]
    with torch.no_grad():
        ti = cp(text=prompts, return_tensors="pt", padding=True).to(dev)
        tf = cm.get_text_features(**ti)
        tf = tf / tf.norm(dim=-1, keepdim=True)
    dfps, cfps = CFG["decode"]["det_fps"], CFG["decode"]["clip_fps"]
    step = dfps // cfps
    for v in vs:
        out = CACHE / v["key"] / "gpu.npz"
        if out.exists():
            print(v["key"], "cached", flush=True)
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        portrait, _ = geometry(v)
        size = (360, 640) if portrait else (640, 360)
        hand_rows, coco_rows, imgs = [], [], []
        batch = []

        def flush(batch):
            for r in hand.predict(batch, conf=CFG["features"]["yolo_hand"]["conf"], imgsz=640, verbose=False, device=0 if dev == "cuda" else "cpu"):
                bx = r.boxes
                area = float((bx.xywhn[:, 2] * bx.xywhn[:, 3]).sum()) if len(bx) else 0.0
                hand_rows.append([len(bx), area, float(bx.conf.max()) if len(bx) else 0.0])
            for r in coco.predict(batch, conf=CFG["features"]["yolo_coco"]["conf"], imgsz=640, verbose=False, device=0 if dev == "cuda" else "cpu"):
                vec = np.zeros(80, np.float32)
                for c, s in zip(r.boxes.cls.int().tolist(), r.boxes.conf.tolist()):
                    vec[c] = max(vec[c], s)
                coco_rows.append(vec)

        for i, f in enumerate(frames(v["path"], dfps, size)):
            batch.append(f)
            if i % step == 0:
                imgs.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            if len(batch) == 32:
                flush(batch)
                batch = []
        if batch:
            flush(batch)
        embs = []
        with torch.no_grad():
            for j in range(0, len(imgs), 64):
                pi = cp(images=imgs[j:j + 64], return_tensors="pt").to(dev)
                e = cm.get_image_features(**pi)
                embs.append((e / e.norm(dim=-1, keepdim=True)).float().cpu())
        emb = torch.cat(embs)
        logits = cm.logit_scale.exp().item() * emb.to(dev) @ tf.T
        prob = logits.softmax(-1).cpu().numpy()
        np.savez_compressed(out, hand=np.asarray(hand_rows, np.float32), coco=np.asarray(coco_rows, np.float32),
                            clip=emb.numpy().astype(np.float32), zs=prob.astype(np.float32), det_fps=dfps, clip_fps=cfps)
        print(v["key"], f"{len(hand_rows)} det {len(imgs)} clip {time.time() - t0:.0f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["low", "gpu"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    vs = list(videos().values())
    if a.only:
        vs = [v for v in vs if v["key"] in a.only]
    if a.stage == "low":
        with ProcessPoolExecutor(a.jobs) as ex:
            for key, msg in ex.map(low_features, vs):
                print(key, msg, flush=True)
    else:
        gpu_features(vs)


if __name__ == "__main__":
    main()
