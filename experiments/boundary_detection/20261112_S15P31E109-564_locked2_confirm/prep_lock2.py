"""마디 1-사: 새로 잠근 24클립(마디 5-1, data/locked2_20261112/manifest.json)을 → 확인 → 1초 임베딩 → 구간(KTS) → 대표 사진 → 판독 작업 목록. 모델 API 호출 없음.

마디 1-잠-1의 `../20261112_S15P31E109-564_locked_score/prep_locked.py`(SHA-256 0e939554…8367)를 복사했다.
kts·emb·segments·frames·rep·list_ts·상수는 **글자 그대로**다. 바꾼 것은 입력뿐이다(PREREG.md 2절):
  (1) selection: 클립 목록을 locked2 manifest에서 만든다(클립 이름 = clip_id, read_s = int(min(480, duration_s))).
  (2) video_path: 다시 자르지 않고 볼륨의 클립 파일(clips/<clip_sha256>.mp4)을 그대로 쓴다. 그래서 cut 대신 check(SHA-256·길이·크기 대조)를 둔다.
  (3) now 방식이 없으므로 frames1s와 now_manifest.json을 뺐다.

PC:  python prep_lock2.py selection     ../../../data/locked2_20261112/manifest.json → selection.json
포드: python prep_lock2.py check         클립 SHA-256·길이·크기를 manifest와 대조하고 WORK/clip_check.json (하나라도 어긋나면 멈춤)
      python prep_lock2.py emb           EmbeddingGemma-2(판 f9972ac2…, fp32) 1초 임베딩
      python prep_lock2.py segments      → segments.json
      python prep_lock2.py frames        → WORK/frames/<448|896|1280>/<클립>/<초:05d>.jpg
      python prep_lock2.py jobs          → jobs.json (지시문은 524 jobs.json의 LIST·PICK 글자 그대로)
"""
import concurrent.futures as CF, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WORK = pathlib.Path(os.environ.get("WORK", HERE / "work"))
CLIPS_DIR = pathlib.Path(os.environ.get("LOCK2_CLIPS", "/workspace/s15p31e109-564-lock2/clips"))   # 읽기만 한다
FRAMES = WORK / "frames"          # frames/<크기>/<클립>/<초:05d>.jpg
EMB = WORK / "emb"

# ---------- common.py 34~38행 그대로 ----------
MAX_S = 480        # 클립마다 앞 480초만 쓴다
PER_MIN = 8        # 구간 경계 후보 분당 8개
MIN_LEN = 2        # 구간 최소 길이(초)
SIZES = (448, 896, 1280)   # 긴 변 픽셀. 원본이 더 작으면 원본 크기.
LIST_SIZE = 448
LIST_MAX = 25      # read_vllm.py 26행 limit_mm_per_prompt={"image": 25}


def selection():
    return json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["clips"]


def segments_all():
    return json.loads((HERE / "segments.json").read_text(encoding="utf-8"))


def rep(a, b):
    """common.py 49~51행: 구간 대표 사진 시점은 구간 한가운데 초. 초 t의 사진은 영상 시각 t+0.5초의 장면이다."""
    return (a + b - 1) // 2


def video_path(c):
    return CLIPS_DIR / f"{c['clip_sha256']}.mp4"


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


# ---------- 바꿈: 클립 목록 (locked2 manifest) ----------
def make_selection():
    M = json.loads((HERE.parents[2] / "data/locked2_20261112/manifest.json").read_text(encoding="utf-8"))
    out = [dict(clip=c["clip_id"], bundle="locked2", clip_sha256=c["clip_sha256"], read_s=int(min(MAX_S, c["duration_s"])), source_key=c["source_id"],
                source_group=c["source_group"], duration_s=c["duration_s"], width=c["width"], height=c["height"], bytes=c["bytes"]) for c in M["clips"]]
    assert len(out) == 24 and len({c["clip"] for c in out}) == 24
    (HERE / "selection.json").write_text(json.dumps(dict(made_from="data/locked2_20261112/manifest.json (PREREG.md 2절)", clips=out), ensure_ascii=False, indent=1), encoding="utf-8")
    print("클립", len(out), "read_s 합", sum(c["read_s"] for c in out), "원본", len({c["source_key"] for c in out}), "채널", len({c["source_group"] for c in out}))


# ---------- 바꿈: 다시 자르지 않고 볼륨 클립을 대조 (PREREG 2절) ----------
def _probe(p):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(p)], capture_output=True, text=True, errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None
    m = re.search(r"Video: .*?, (\d{2,5})x(\d{2,5})", r.stderr)
    return dur, (int(m.group(1)), int(m.group(2))) if m else None


def _check_one(c):
    p = video_path(c)
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    dur, wh = _probe(p)
    return dict(clip=c["clip"], sha_ok=h == c["clip_sha256"], bytes_ok=p.stat().st_size == c["bytes"], duration_s=dur, expect_duration_s=c["duration_s"],
                duration_ok=dur is not None and abs(dur - c["duration_s"]) <= 0.1, size=wh, size_ok=wh == (c["width"], c["height"]))


def check():
    with CF.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(_check_one, selection()))
    bad = [r["clip"] for r in res if not (r["sha_ok"] and r["bytes_ok"] and r["duration_ok"] and r["size_ok"])]
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "clip_check.json").write_text(json.dumps(dict(ffmpeg=ffmpeg(), clips=res, bad=bad), indent=1), encoding="utf-8")
    print("대조", len(res), "어긋남", bad, flush=True)
    if bad:
        sys.exit(3)


# ---------- prep.py 12~39행 그대로 ----------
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


# ---------- prep.py 59~89행 (AI100 재사용 갈래만 뺌: 잠근 클립은 모두 AI300) ----------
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


# ---------- prep.py 92~103행 그대로 ----------
def segments():
    out = {}
    for c in selection():
        q = EMB / f"{c['clip']}.npy"
        if not q.exists() or len(np.load(q)) < c["read_s"] - 1:
            continue
        f = np.load(q).astype(np.float64)[:MAX_S]
        n = min(len(f), c["read_s"])
        e = [0] + kts(f[:n], PER_MIN * n // 60, MIN_LEN) + [n]
        out[c["clip"]] = [[a, b] for a, b in zip(e, e[1:])]
    (HERE / "segments.json").write_text(json.dumps(out), encoding="utf-8")
    print("클립", len(out), "구간", sum(len(v) for v in out.values()))


# ---------- prep.py 106~129행 그대로 ----------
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


# ---------- 새로: 목록 사진 25장 규칙과 작업 목록 (PREREG 2절) ----------
def list_ts(seg):
    m = len(seg)
    idx = list(range(m)) if m <= LIST_MAX else [round(i * (m - 1) / (LIST_MAX - 1)) for i in range(LIST_MAX)]
    return [rep(*seg[i]) for i in idx]


def make_jobs():
    S = segments_all()
    P = json.loads((HERE / "prompts_524.json").read_text(encoding="utf-8"))
    sel = selection()
    J = dict(FREE=P["FREE"], LIST=P["LIST"], PICK=P["PICK"],
             jobs=[dict(clip=c["clip"], seg=i, a=a, b=b, t=rep(a, b)) for c in sel for i, (a, b) in enumerate(S[c["clip"]])],
             clips={c["clip"]: list_ts(S[c["clip"]]) for c in sel})
    (HERE / "jobs.json").write_text(json.dumps(J, ensure_ascii=False), encoding="utf-8")
    print("구간", len(J["jobs"]), "목록 사진", sum(len(v) for v in J["clips"].values()), "25장 넘는 클립", sum(len(S[c["clip"]]) > LIST_MAX for c in sel))


if __name__ == "__main__":
    dict(selection=make_selection, check=check, emb=emb, segments=segments, frames=frames, jobs=make_jobs)[sys.argv[1]]()
