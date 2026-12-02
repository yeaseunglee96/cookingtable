"""임베딩 → 구간(KTS 분당 8개) → 대표 사진. 모델 API 호출 없음(임베딩은 로컬 GPU).

python prep.py emb       선택 클립의 앞 180초 임베딩을 모은다. 이미 있는 AI100 임베딩은 그대로 쓴다.
python prep.py segments  → segments.json {클립: [[시작 초, 끝 초], ...]}
python prep.py frames    → WORK/frames/<크기>/<클립>/<초:05d>.jpg  (이미 있으면 건너뜀. 학습 때 사진을 다시 뽑는 스크립트이기도 하다)
"""
import json, pathlib, shutil, subprocess, sys, tempfile, time
import numpy as np
from common import *


def kts(feats, k, min_len):
    """KTS(커널 시간 분할). S15P31E109-402 loop.py의 kts와 같은 식."""
    n = len(feats)
    k = min(k, n // min_len - 1)
    if k <= 0:
        return []
    gram = feats @ feats.T
    prefix = np.zeros((n + 1, n + 1))
    prefix[1:, 1:] = gram.cumsum(0).cumsum(1)
    coh = np.full((n + 1, n + 1), -np.inf)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        coh[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int64)
    dp[0, 0] = 0.0
    for s in range(1, k + 2):
        for j in range(s * min_len, n + 1):
            ii = np.arange((s - 1) * min_len, j - min_len + 1)
            vals = dp[s - 1, ii] + coh[ii, j]
            b = int(np.argmax(vals))
            dp[s, j], back[s, j] = vals[b], ii[b]
    j, out = n, []
    for s in range(k + 1, 0, -1):
        j = int(back[s, j])
        if j > 0:
            out.append(j)
    return sorted(out)


def existing(c):
    """이미 만든 AI100 임베딩(LFS 포인터가 아닌 실제 파일)을 찾는다."""
    if c["bundle"] != "ai100":
        return None
    name = "ai100-" + c["clip_sha256"][:12] + ".npy"
    for d in EMB_SOURCES:
        p = d / name
        if p.exists() and p.stat().st_size > 1024:
            return p
    return None


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def emb():
    EMB.mkdir(parents=True, exist_ok=True)
    todo, reused = [], 0
    for c in selection():
        q = EMB / f"{c['clip']}.npy"
        if q.exists() and len(np.load(q)) >= c["read_s"] - 1:
            continue
        p = existing(c)
        if p is not None:
            np.save(q, np.load(p)[:MAX_S]); reused += 1
        else:
            todo.append(c)
    print("재사용", reused, "새로 계산", len(todo), flush=True)
    if not todo:
        return
    import torch
    from PIL import Image
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("google/embeddinggemma-2", revision="f9972ac22e696a105c482202646979e33e4b5a1e", device="cuda", model_kwargs={"torch_dtype": torch.float32}, config_kwargs={"audio_config": None})
    for c in todo:
        t0 = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-t", str(c["read_s"]), "-i", str(video_path(c)), "-vf", "fps=1:round=near,scale=640:-2", "-q:v", "4", f"{tmp}/%05d.jpg"], check=True)
            files = sorted(pathlib.Path(tmp).glob("*.jpg"))
            out = []
            for i in range(0, len(files), 8):
                ims = [Image.open(f).convert("RGB") for f in files[i:i + 8]]
                out.append(m.encode([{"image": im} for im in ims], batch_size=8, normalize_embeddings=True, convert_to_numpy=True))
        e = np.concatenate(out).astype(np.float32)
        np.save(EMB / f"{c['clip']}.npy", e)
        print(c["clip"], e.shape, round(time.time() - t0, 1), flush=True)


def segments():
    out = {}
    for c in selection():
        q = EMB / f"{c['clip']}.npy"
        if not q.exists() or len(np.load(q)) < c["read_s"] - 1:
            continue   # 아직 임베딩이 없는 클립은 다음 실행에서 더한다. 구간은 임베딩만으로 정해지므로 다시 돌려도 같다
        f = np.load(q).astype(np.float64)[:MAX_S]
        n = min(len(f), c["read_s"])
        e = [0] + kts(f[:n], PER_MIN * n // 60, MIN_LEN) + [n]
        out[c["clip"]] = [[a, b] for a, b in zip(e, e[1:])]
    (HERE / "segments.json").write_text(json.dumps(out), encoding="utf-8")
    print("클립", len(out), "구간", sum(len(v) for v in out.values()))


def frames():
    import cv2
    from PIL import Image
    S = segments_all()
    for c in selection():
        if c["clip"] not in S:
            continue
        cap = cv2.VideoCapture(str(video_path(c)))
        assert cap.isOpened(), c["video"]
        fps = cap.get(cv2.CAP_PROP_FPS)
        for a, b in S[c["clip"]]:
            t = rep(a, b)
            if all((FRAMES / str(w) / c["clip"] / f"{t:05d}.jpg").exists() for w in SIZES):
                continue
            cap.set(cv2.CAP_PROP_POS_FRAMES, round((t + 0.5) * fps))
            ok, fr = cap.read()
            assert ok, (c["clip"], t)
            im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
            for w in SIZES:
                r = min(1.0, w / max(im.size))
                p = FRAMES / str(w) / c["clip"] / f"{t:05d}.jpg"; p.parent.mkdir(parents=True, exist_ok=True)
                (im if r == 1.0 else im.resize((round(im.width * r / 2) * 2, round(im.height * r / 2) * 2), Image.LANCZOS)).save(p, quality=90)
        cap.release()
        print(c["clip"], len(S[c["clip"]]), "장", flush=True)


if __name__ == "__main__":
    {"emb": emb, "segments": segments, "frames": frames}[sys.argv[1]]()
