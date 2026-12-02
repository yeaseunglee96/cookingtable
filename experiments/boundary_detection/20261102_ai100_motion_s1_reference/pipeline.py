"""AI100 움직임 S1(375 판정 B 재현): 영상 → 1fps 640px 프레임 + 4fps 흑백 320px 프레임 → CLIP B/16 임베딩 + 움직임 특징
→ LightGBM 두 모델(행위·대상) → 초마다 경계 강도. 모델 API 호출 없음(로컬 CPU·GPU).

375 코드(20261102_S15P31E109-375_s1_strength)의 motion.features · shape_learn.channels(models=("b16",), kts=False, motion=True)
· scorers.cos_change/zn/foote · lab.pick을 그대로 옮겼다. 375는 다른 PC 경로(lab.ROOT)에 묶여 있어 여기서는 경로만 인자로 받는다.

단계별 시간을 따로 잰다(서비스 조건: 10분 영상을 10분 이하로 처리).
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import time

import numpy as np

CTX = 3
B16 = ("ViT-B-16", "laion2b_s34b_b88k")


def ffmpeg_bin() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def extract(src: pathlib.Path, out: pathlib.Path, kind: str) -> int:
    """kind='1fps' → 640px 컬러(369 run_luna와 같은 필터), '4fps' → 320px 흑백(375 refetch_4fps와 같은 필터)."""
    vf = {"1fps": "fps=1:round=near,scale=640:-2", "4fps": "fps=4:round=near,scale=320:-2,format=gray"}[kind]
    q = {"1fps": "4", "4fps": "5"}[kind]
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-i", str(src), "-an", "-vf", vf, "-q:v", q,
                    "-start_number", "0", "-y", str(out / "%05d.jpg")], check=True)
    return len(list(out.glob("*.jpg")))


# ---------- 375 motion.features 그대로 ----------
def motion_features(frames4: pathlib.Path) -> np.ndarray:
    import cv2
    files = sorted(frames4.glob("*.jpg"))
    g = [cv2.imread(str(f), cv2.IMREAD_GRAYSCALE).astype(np.float32) for f in files]
    H, W = g[0].shape
    per = []
    for a, b in zip(g[:-1], g[1:]):
        d = np.abs(b - a)
        cells = d[: H // 4 * 4, : W // 4 * 4].reshape(4, H // 4, 4, W // 4).mean((1, 3)).ravel()
        flow = cv2.calcOpticalFlowFarneback(a.astype(np.uint8), b.astype(np.uint8), None, 0.5, 3, 15, 3, 5, 1.2, 0)
        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        hist = np.bincount((ang.ravel() / (2 * np.pi) * 8).astype(int) % 8, weights=mag.ravel(), minlength=8) / mag.size
        per.append(np.concatenate([cells, [d.mean(), mag.mean(), np.percentile(mag, 90)], hist]))
    per = np.array(per)
    n = len(g) // 4
    return np.stack([per[max(0, 4 * t - 2):4 * t + 2].mean(0) for t in range(n)]).astype(np.float32)


# ---------- CLIP B/16 1fps 임베딩(375 demo_ai100.ensure_emb와 같은 모델·정규화) ----------
_CLIP = {}


def clip_embed(frames1: pathlib.Path, batch: int = 64) -> np.ndarray:
    import open_clip
    import torch
    from PIL import Image
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if dev not in _CLIP:
        m, _, pre = open_clip.create_model_and_transforms(B16[0], pretrained=B16[1], device=dev)
        m.eval()
        _CLIP[dev] = (m, pre)
    m, pre = _CLIP[dev]
    files = sorted(frames1.glob("*.jpg"))
    feats = []
    with torch.no_grad(), torch.autocast(dev, enabled=dev == "cuda"):
        for i in range(0, len(files), batch):
            x = torch.stack([pre(Image.open(f).convert("RGB")) for f in files[i:i + batch]]).to(dev)
            feats.append(torch.nn.functional.normalize(m.encode_image(x).float(), dim=-1).cpu().numpy())
    return np.concatenate(feats).astype(np.float32)


# ---------- 375 scorers ----------
def cos_change(e, w=1):
    n = len(e)
    c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0)
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w)
        a = (c[i] - c[a0]) / (i - a0)
        b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


def zn(s):
    s = np.asarray(s, float)
    return (s - s[1:].mean()) / (s[1:].std() + 1e-9)


def foote(e, k=4):
    n = len(e)
    S = e @ e.T
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - k), min(n, i + k)
        s[i] = S[a0:i, a0:i].mean() + S[i:b1, i:b1].mean() - 2 * S[a0:i, i:b1].mean()
    return s


def rank01(s):
    r = np.argsort(np.argsort(s))
    return r / max(1, len(s) - 1)


def channels(e: np.ndarray, mf: np.ndarray | None) -> np.ndarray:
    """375 shape_learn.channels(models=("b16",), kts=False, motion=mf is not None)와 같은 열 순서."""
    n = len(e)
    ch = []
    for w in (1, 2, 3, 4):
        s = cos_change(e, w)
        ch += [zn(s), rank01(s)]
    ch += [zn(foote(e, 2)), zn(foote(e, 4))]
    if mf is not None:
        mf = np.vstack([mf, np.repeat(mf[-1:], max(0, n - len(mf)), 0)])[:n]
        dm = np.vstack([np.zeros((1, mf.shape[1])), np.abs(np.diff(mf, axis=0))])
        ch += [zn(c) for c in mf.T] + [zn(c) for c in dm.T]
    X = np.stack(ch, 1)
    ctx = [np.roll(X, k, 0) for k in range(-CTX, CTX + 1) if k != 0]
    return np.concatenate([X] + ctx, 1).astype(np.float32)


def labels(n, refs, tol=1.0):
    """375 shape_learn.labels: 경계 ±1초 안 표본을 1. refs = {"fine": [...], "coarse": [...]}처럼 층 이름은 자유."""
    t = np.arange(n) - 0.5
    y = {}
    for lv, r in refs.items():
        r = np.array(r) if len(r) else np.array([-99.0])
        y[lv] = (np.abs(t[:, None] - r[None, :]).min(1) <= tol).astype(np.float32)
        y[lv][0] = 0
    return y


PARAMS = dict(objective="binary", learning_rate=0.05, num_leaves=31, min_data_in_leaf=40, feature_fraction=0.7,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=0, num_threads=8)


def strength(pa, po):
    """375 obj_first: 대상 확률 + 0.5 × 행위 확률. 첫 칸은 0."""
    s = po + 0.5 * pa
    s[0] = 0
    return s


def pick(s, k, gap=2, dur=None):
    """375 lab.pick 그대로: 높은 봉우리부터 k개, 2초 간격 억제, 영상 끝 1초 제외. 반환 = 경계 시각(초 i-0.5)."""
    order = np.argsort(-s[1:], kind="stable") + 1
    chosen = []
    taken = np.zeros(len(s) + gap + 1, bool)
    for i in order:
        if len(chosen) >= k:
            break
        t = i - 0.5
        if dur is not None and not (1.0 < t < dur - 1.0):
            continue
        if not taken[max(0, i - gap + 1):i + gap].any():
            chosen.append(int(i))
            taken[i] = True
    return sorted(i - 0.5 for i in chosen)


def process(src: pathlib.Path, work: pathlib.Path, models=None) -> dict:
    """영상 하나를 끝까지 처리하고 단계별 벽시계 시간을 돌려준다. models=(행위 모델, 대상 모델)이면 강도까지."""
    T = {}
    t = time.perf_counter(); n1 = extract(src, work / "f1", "1fps"); T["extract_1fps_s"] = time.perf_counter() - t
    t = time.perf_counter(); n4 = extract(src, work / "f4", "4fps"); T["extract_4fps_s"] = time.perf_counter() - t
    t = time.perf_counter(); mf = motion_features(work / "f4"); T["optical_flow_s"] = time.perf_counter() - t
    t = time.perf_counter(); e = clip_embed(work / "f1"); T["clip_embed_s"] = time.perf_counter() - t
    t = time.perf_counter(); X = channels(e, mf); T["features_s"] = time.perf_counter() - t
    out = dict(frames_1fps=n1, frames_4fps=n4, seconds=len(e), timing=T)
    np.save(work / "emb.npy", e); np.save(work / "motion4.npy", mf)
    if models:
        t = time.perf_counter(); s = strength(models[0].predict(X), models[1].predict(X)); T["model_s"] = time.perf_counter() - t
        out["strength"] = s
    T["total_s"] = sum(v for k, v in T.items() if k != "total_s")
    return out


if __name__ == "__main__":
    import sys
    r = process(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
    print(json.dumps({k: v for k, v in r.items() if k != "strength"}, ensure_ascii=False, indent=1))
