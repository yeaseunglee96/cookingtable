"""마디 1-카: 사람 라벨 영상 23편 → 1초 임베딩 → 구간(KTS) → 구간 대표 사진(1280) → '지금'용 1초 사진 → 작업 목록. 모델 API 호출 없음.

구간·사진 식은 마디 1-잠-1의 `../20261112_S15P31E109-564_locked_score/prep_locked.py`(SHA-256 0e939554…8367)를 **식을 바꾸지 않고** 옮겼다
(kts, emb, segments, frames, frames1s, rep). 바꾼 것(PREREG.md 3절):
  (1) 영상 목록: 잘라 낸 클립이 아니라 볼륨에 올린 원본 영상 그대로(`$VIDEOS/<영상 id>.mp4`). 자르기 단계 없음.
  (2) 읽는 길이: 앞 480초 제한(MAX_S)을 두지 않고 영상 전체(read_s = 영상 길이의 정수 초, ffmpeg로 잰 값).
      사람 라벨이 영상 전체에 붙어 있어서다. 구간 수 = KTS 경계 8 x read_s // 60개(prep_locked와 같은 식).
  (3) 대표 사진은 1280 하나만 저장(방식 셋 모두 1280 또는 1초 사진만 쓴다. 목록 만들기 LIST 단계가 없다).

python prep_holdout.py probe → emb → segments → frames → frames1s → jobs
"""
import json, os, pathlib, re, shutil, subprocess, sys, tempfile, time
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WORK = pathlib.Path(os.environ.get("WORK", HERE / "work"))
VIDEOS = pathlib.Path(os.environ.get("VIDEOS", "/workspace/s15p31e109-697-holdout/videos"))
FRAMES = WORK / "frames"          # frames/1280/<영상>/<초:05d>.jpg
FRAMES1S = WORK / "frames1s"      # frames1s/<영상>/<초:05d>.jpg
EMB = WORK / "emb"

PER_MIN = 8        # prep_locked: 구간 경계 후보 분당 8개
MIN_LEN = 2        # prep_locked: 구간 최소 길이(초)
SIZES = (1280,)    # 긴 변 픽셀. 원본이 더 작으면 원본 크기


def selection():
    return json.loads((WORK / "selection.json").read_text(encoding="utf-8"))["clips"]


def segments_all():
    return json.loads((WORK / "segments.json").read_text(encoding="utf-8"))


def rep(a, b):
    """구간 대표 사진 시점은 구간 한가운데 초. 초 t의 사진은 영상 시각 t+0.5초의 장면이다."""
    return (a + b - 1) // 2


def video_path(c):
    return VIDEOS / f"{c['clip']}.mp4"


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _probe(p):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(p)], capture_output=True, text=True, errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None
    m = re.search(r"Video: .*?, (\d{2,5})x(\d{2,5})", r.stderr)
    return dur, (int(m.group(1)), int(m.group(2))) if m else None


def probe():
    """labels.json의 영상마다 길이·크기를 재고 SHA-256이 oid와 같은지 확인한다."""
    import hashlib
    L = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))["videos"]
    out, bad = [], []
    for v, x in L.items():
        p = VIDEOS / f"{v}.mp4"
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        dur, wh = _probe(p)
        c = dict(clip=v, set=x["set"], oid=x["oid"], sha_ok=("sha256:" + h) == x["oid"], duration_s=dur, size=wh, read_s=int(dur))
        out.append(c)
        if not c["sha_ok"]:
            bad.append(v)
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "selection.json").write_text(json.dumps(dict(clips=out, bad=bad), indent=1), encoding="utf-8")
    print("영상", len(out), "read_s 합", sum(c["read_s"] for c in out), "해시 어긋남", bad, flush=True)
    if bad:
        sys.exit(3)


# ---------- prep_locked.py kts 그대로 ----------
def kts(feats, k, min_len):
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


# ---------- prep_locked.py emb 그대로(영상 경로만) ----------
def emb():
    EMB.mkdir(parents=True, exist_ok=True)
    todo = []
    for c in selection():
        q = EMB / f"{c['clip']}.npy"
        if q.exists() and len(np.load(q)) >= c["read_s"] - 1:
            continue
        todo.append(c)
    print("새로 계산", len(todo), flush=True)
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


# ---------- prep_locked.py segments 그대로(MAX_S 제한만 뺌) ----------
def segments():
    out = {}
    for c in selection():
        q = EMB / f"{c['clip']}.npy"
        if not q.exists() or len(np.load(q)) < c["read_s"] - 1:
            continue
        f = np.load(q).astype(np.float64)
        n = min(len(f), c["read_s"])
        e = [0] + kts(f[:n], PER_MIN * n // 60, MIN_LEN) + [n]
        out[c["clip"]] = [[a, b] for a, b in zip(e, e[1:])]
    (WORK / "segments.json").write_text(json.dumps(out), encoding="utf-8")
    print("영상", len(out), "구간", sum(len(v) for v in out.values()), flush=True)


FALLBACK = []


def _ffmpeg_frame(p, sec):
    import io
    from PIL import Image
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{sec:.3f}", "-i", str(p), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


# ---------- prep_locked.py frames 그대로(크기 1280만, OpenCV가 못 읽을 때 ffmpeg) ----------
def frames():
    import cv2
    from PIL import Image
    S = segments_all()
    for c in selection():
        if c["clip"] not in S:
            continue
        cap = cv2.VideoCapture(str(video_path(c)))
        assert cap.isOpened(), c["clip"]
        fps = cap.get(cv2.CAP_PROP_FPS)
        for a, b in S[c["clip"]]:
            t = rep(a, b)
            if all((FRAMES / str(w) / c["clip"] / f"{t:05d}.jpg").exists() for w in SIZES):
                continue
            cap.set(cv2.CAP_PROP_POS_FRAMES, round((t + 0.5) * fps))
            ok, fr = cap.read()
            if ok:
                im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
            else:
                # 1-카 고침(2026-11-12 19:30): OpenCV가 AV1 영상(sha256-6ab41cfcdba4 등)을 읽지 못해 첫 포드가 여기서 멈췄다.
                # OpenCV로 못 읽을 때만 ffmpeg로 같은 시각(t+0.5초)의 장면 한 장을 뽑는다. 임베딩·1초 사진은 처음부터 ffmpeg였다.
                im = _ffmpeg_frame(video_path(c), t + 0.5)
                FALLBACK.append([c["clip"], t])
            for w in SIZES:
                r = min(1.0, w / max(im.size))
                p = FRAMES / str(w) / c["clip"] / f"{t:05d}.jpg"; p.parent.mkdir(parents=True, exist_ok=True)
                (im if r == 1.0 else im.resize((round(im.width * r / 2) * 2, round(im.height * r / 2) * 2), Image.LANCZOS)).save(p, quality=90)
        cap.release()
        print(c["clip"], len(S[c["clip"]]), "장", flush=True)
    (WORK / "frames_fallback.json").write_text(json.dumps(FALLBACK), encoding="utf-8")
    print("ffmpeg로 뽑은 사진", len(FALLBACK), flush=True)


# ---------- prep_locked.py frames1s 그대로 ----------
def frames1s():
    for c in selection():
        d = FRAMES1S / c["clip"]
        if d.exists() and len(list(d.glob("*.jpg"))) >= c["read_s"]:
            continue
        d.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-t", str(c["read_s"]), "-i", str(video_path(c)), "-vf", "fps=1:round=near,scale=640:-2", "-q:v", "4", f"{tmp}/%05d.jpg"], check=True)
            files = sorted(pathlib.Path(tmp).glob("*.jpg"))
            for t, f in enumerate(files[:c["read_s"]]):
                shutil.move(str(f), d / f"{t:05d}.jpg")
        print(c["clip"], "1초 사진", len(list(d.glob("*.jpg"))), flush=True)


def make_jobs():
    S = segments_all(); sel = selection()
    J = dict(jobs=[dict(clip=c["clip"], set=c["set"], seg=i, a=a, b=b, t=rep(a, b)) for c in sel for i, (a, b) in enumerate(S[c["clip"]])])
    (WORK / "jobs.json").write_text(json.dumps(J, ensure_ascii=False), encoding="utf-8")
    # '지금' 판독 범위: 1초 사진이 실제로 있는 초까지(read_s보다 적게 뽑힌 영상이 있으면 그 수)
    man = {c["clip"]: dict(seconds=min(c["read_s"], len(list((FRAMES1S / c["clip"]).glob("*.jpg"))))) for c in sel}
    (WORK / "now_manifest.json").write_text(json.dumps(dict(clips=man)), encoding="utf-8")
    print("구간", len(J["jobs"]), "지금 판독 초", sum(v["seconds"] for v in man.values()), flush=True)


if __name__ == "__main__":
    dict(probe=probe, emb=emb, segments=segments, frames=frames, frames1s=frames1s, jobs=make_jobs)[sys.argv[1]]()
