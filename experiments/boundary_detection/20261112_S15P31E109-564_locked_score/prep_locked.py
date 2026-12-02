"""마디 1-잠-1: 잠근 클립 35개를 다시 자르고 → 1초 임베딩 → 구간(KTS) → 대표 사진 → 판독 작업 목록. 모델 API 호출 없음.

구간 나누기는 PREREG.md 2절대로 1-다-0의 `prep.py`(12~39행 kts, 59~89행 emb, 92~103행 segments, 106~129행 frames)와
`common.py`(34~38행 상수, 49~51행 rep)를 **식을 바꾸지 않고** 옮겼다. 바꾼 것은 입력 경로(HERE·WORK·video_path)와 클립 목록뿐이다.
새로 더한 것은 PREREG가 정한 세 가지다: 다시 자르기와 확인(5-2절), 목록 사진 25장 규칙(2절), `now`용 1초 사진(1절).

PC:  python prep_locked.py selection     locked_clips.json → selection.json (클립 이름 ai300-<clip_sha256 앞 12자>)
포드: python prep_locked.py cut          볼륨 원본에서 manifest 명령으로 자르고 cut_check.json (길이·크기가 어긋나면 멈춤)
      python prep_locked.py emb          EmbeddingGemma-2(판 f9972ac2…, fp32) 1초 임베딩
      python prep_locked.py segments     → segments.json
      python prep_locked.py frames       → WORK/frames/<448|896|1280>/<클립>/<초:05d>.jpg
      python prep_locked.py frames1s     → WORK/frames1s/<클립>/<초:05d>.jpg (now 판독용 1초 사진, 가로 640, read_ek가 448로 줄인다)
      python prep_locked.py jobs         → jobs.json (지시문은 524 jobs.json의 LIST·PICK 글자 그대로), now_manifest.json
"""
import concurrent.futures as CF, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WORK = pathlib.Path(os.environ.get("WORK", HERE / "work"))
SOURCES = pathlib.Path(os.environ.get("SOURCES", "/workspace/s15p31e109-559-ai300/sources"))
CLIPS_DIR = WORK / "clips"
FRAMES = WORK / "frames"          # frames/<크기>/<클립>/<초:05d>.jpg
FRAMES1S = WORK / "frames1s"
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
    return CLIPS_DIR / c["clip_sha256"] / "video.mp4"


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


# ---------- 새로: 클립 목록 ----------
def make_selection():
    L = json.loads((HERE / "locked_clips.json").read_text(encoding="utf-8"))["clips"]
    out = [dict(clip="ai300-" + c["clip_sha256"][:12], bundle="ai300", clip_sha256=c["clip_sha256"], video=c["video"], read_s=int(min(MAX_S, c["read_s"])),
                source_key=c["source_key"], source_group=c["source_group"], original=c["original_volume_location"].rsplit("/", 1)[1],
                original_keep=c["original_keep"], crop_xywh=c["crop_xywh"], duration_s=c["duration_s"], width=c["width"], height=c["height"], ffmpeg=c["ffmpeg"]) for c in L]
    assert len(out) == 35 and len({c["clip"] for c in out}) == 35
    (HERE / "selection.json").write_text(json.dumps(dict(made_from="locked_clips.json (PREREG.md 5-1절)", clips=out), ensure_ascii=False, indent=1), encoding="utf-8")
    print("클립", len(out), "read_s 합", sum(c["read_s"] for c in out), "원본", len({c["source_key"] for c in out}))


# ---------- 새로: 다시 자르기와 확인 (PREREG 5-2절) ----------
def _probe(p):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(p)], capture_output=True, text=True, errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None
    m = re.search(r"Video: .*?, (\d{2,5})x(\d{2,5})", r.stderr)
    return dur, (int(m.group(1)), int(m.group(2))) if m else None


def _cut_one(c):
    out = video_path(c); out.parent.mkdir(parents=True, exist_ok=True)
    src = SOURCES / c["original"]
    cmd = c["ffmpeg"].split()
    assert cmd[0] == "ffmpeg" and "<original>" in cmd and "<clip>" in cmd, c["ffmpeg"]
    cmd = [ffmpeg()] + [str(src) if x == "<original>" else str(out) if x == "<clip>" else x for x in cmd[1:]]
    t0 = time.time()
    if not (out.exists() and out.stat().st_size > 1024):
        tmp = out.with_suffix(".part.mp4")
        cmd[-1] = str(tmp)
        subprocess.run(cmd, check=True, capture_output=True)
        tmp.rename(out)
    h = hashlib.sha256(out.read_bytes()).hexdigest()
    dur, wh = _probe(out)
    return dict(clip=c["clip"], sha256=h, same_bytes=h == c["clip_sha256"], duration_s=dur, expect_duration_s=c["duration_s"], size=wh, expect_size=[c["width"], c["height"]],
                duration_ok=dur is not None and abs(dur - c["duration_s"]) <= 0.1, size_ok=wh == (c["width"], c["height"]), cut_s=round(time.time() - t0, 1), bytes=out.stat().st_size)


def cut():
    S = selection()
    with CF.ThreadPoolExecutor(int(os.environ.get("CUT_JOBS", "6"))) as ex:
        res = list(ex.map(_cut_one, S))
    rep_ = dict(ffmpeg=ffmpeg(), imageio_ffmpeg=__import__("imageio_ffmpeg").__version__, clips=res, same_bytes=sum(r["same_bytes"] for r in res),
                bad=[r["clip"] for r in res if not (r["duration_ok"] and r["size_ok"])])
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "cut_check.json").write_text(json.dumps(rep_, indent=1), encoding="utf-8")
    print("자름", len(res), "바이트 같음", rep_["same_bytes"], "길이·크기 어긋남", rep_["bad"], flush=True)
    if rep_["bad"]:
        sys.exit(3)   # PREREG 5-2절: 길이·크기가 하나라도 어긋나면 멈춘다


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


# ---------- 새로: now용 1초 사진 (임베딩과 같은 ffmpeg 명령으로 뽑고, 초 t = 0부터 센 번호) ----------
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
    (HERE / "now_manifest.json").write_text(json.dumps(dict(clips={c["clip"]: dict(seconds=c["read_s"]) for c in sel})), encoding="utf-8")
    print("구간", len(J["jobs"]), "목록 사진", sum(len(v) for v in J["clips"].values()), "25장 넘는 클립", sum(len(S[c["clip"]]) > LIST_MAX for c in sel))


if __name__ == "__main__":
    dict(selection=make_selection, cut=cut, emb=emb, segments=segments, frames=frames, frames1s=frames1s, jobs=make_jobs)[sys.argv[1]]()
