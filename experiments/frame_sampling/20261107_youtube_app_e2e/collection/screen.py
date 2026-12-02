# S15P31E109-291 AI200 collection/screen.py 사본(origin/master). 바꾼 것: ROOT·YTDLP 경로 두 줄뿐.
"""AI200 후보 다운로드 + 컷 검출 + 대표 프레임 시트.

python screen.py <youtube_id> [...]
- originals/<id>.mp4 : 720p 이하 영상 스트림 원본(무음). 다시 받지 않는다.
- screen/<id>.json   : 메타·SHA-256·컷 목록·연속 구간(shot)
- screen/<id>.jpg    : 긴 shot 상위 4개 × 4프레임 시트(사람이 구도·자막을 판단)
"""
import hashlib, json, pathlib, subprocess, sys
import cv2, numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]  # 작업 폴더(저장소 밖). AI200 screen.py와 판정 규칙은 같다
YTDLP = "yt-dlp"
ORIG, SCR = ROOT / "originals", ROOT / "screen"
ORIG.mkdir(exist_ok=True); SCR.mkdir(exist_ok=True)
FMT = "bv*[height<=720][vcodec^=avc1][ext=mp4]/bv*[height<=720][ext=mp4]/bv*[height<=720]"
STEP = 0.5        # 컷 검출 표본 간격(초)
CUT_CORR = 0.55   # 인접 표본 HSV 히스토그램 상관이 이보다 낮으면 컷 후보
MIN_SHOT = 20.0   # 시트에 올릴 최소 연속 길이(초)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def download(vid):
    out = ORIG / f"{vid}.mp4"
    meta_p = SCR / f"{vid}.meta.json"
    if not meta_p.exists():
        r = subprocess.run([str(YTDLP), "-J", "--no-warnings", f"https://www.youtube.com/watch?v={vid}"],
                           capture_output=True, text=True, encoding="utf-8", timeout=180)
        if r.returncode: raise RuntimeError(r.stderr[-400:])
        m = json.loads(r.stdout)
        keep = {k: m.get(k) for k in ("id", "title", "channel", "channel_id", "uploader", "duration", "license",
                                       "upload_date", "webpage_url", "playlist_id")}
        meta_p.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    if not out.exists():
        tmp = ORIG / f"{vid}.part.mp4"
        r = subprocess.run([str(YTDLP), "--no-warnings", "--no-progress", "--no-playlist", "-f", FMT,
                            "--max-filesize", "1500M", "-o", str(tmp), f"https://www.youtube.com/watch?v={vid}"],
                           capture_output=True, text=True, encoding="utf-8", timeout=1800)
        if r.returncode or not tmp.exists(): raise RuntimeError(r.stderr[-400:])
        tmp.rename(out)
    return out, json.loads(meta_p.read_text(encoding="utf-8"))


ORB = cv2.ORB_create(800)
BF = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
MOVE_SCALE, MOVE_PX = 0.015, 4.0   # 640px 폭 기준, 인접 표본 사이 전역 줌·이동 한도


def camera_move(a, b):
    """인접 표본 사이 전역 변환. 특징이 부족하면 None(판단 불가)."""
    ka, da = ORB.detectAndCompute(a, None); kb, db = ORB.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < 40 or len(kb) < 40: return None
    m = BF.match(da, db)
    if len(m) < 30: return None
    src = np.float32([ka[x.queryIdx].pt for x in m]); dst = np.float32([kb[x.trainIdx].pt for x in m])
    M, inl = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=2.0)
    if M is None or inl.sum() < 25 or inl.sum() < 0.3 * min(len(ka), len(kb)):
        return "jump"  # 특징은 충분한데 서로 이어지지 않음: 비슷한 장면 사이 점프컷
    return float(np.hypot(M[0, 0], M[1, 0])), float(np.hypot(M[0, 2], M[1, 2]))


def shots(path):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS); n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    dur = n / fps; cuts = []; moves = []; prev = prev_g = pending = prev_s = None
    every = max(1, round(fps * STEP)); i = 0; fdiff = []
    while True:
        ok, fr = cap.read(); t = round(i / fps, 3); i += 1
        if not ok: break
        # 모든 프레임: 160x90 회색 평균 차이(고정 카메라 점프컷은 한 프레임에서만 튄다)
        s = cv2.cvtColor(cv2.resize(fr, (160, 90)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        fdiff.append(float(np.abs(s - prev_s).mean()) if prev_s is not None else 0.0); prev_s = s
        if (i - 1) % every: continue
        t = round(t, 2)
        hsv = cv2.cvtColor(cv2.resize(fr, (160, 90)), cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [32, 16], [0, 180, 0, 256]); cv2.normalize(hist, hist)
        g = cv2.cvtColor(cv2.resize(fr, (640, 360)), cv2.COLOR_BGR2GRAY)
        # 점프·이동 후보는 다음 표본에서 '후보 직전 화면 ↔ 지금 화면'으로 한 번 더 확인한다.
        # 칼질·김처럼 한 표본만 흐려진 경우는 다시 이어지므로 버려진다.
        if pending is not None:
            kind, pt, anchor = pending; pending = None
            mv = camera_move(anchor, g)
            if kind == "move" and mv not in (None, "jump") and (abs(mv[0] - 1) > MOVE_SCALE or mv[1] > MOVE_PX): moves.append(pt)
        if prev is not None and cv2.compareHist(prev, hist, cv2.HISTCMP_CORREL) < CUT_CORR:
            cuts.append(t)
        elif prev_g is not None:
            mv = camera_move(prev_g, g)
            if mv not in (None, "jump") and (abs(mv[0] - 1) > MOVE_SCALE or mv[1] > MOVE_PX): pending = ("move", t, prev_g)
        prev, prev_g = hist, g
    # 고립된 프레임 급변 = 점프컷. 주변 2초 중앙값의 6배·12 이상이고 바로 앞뒤 프레임은 그 절반 미만.
    d = np.array(fdiff); win = max(1, int(fps))
    for k in range(1, len(d) - 1):
        if d[k] < 12: continue
        local = np.median(d[max(0, k - win):k + win])
        if d[k] >= 6 * local and d[k - 1] < 0.5 * d[k] and d[k + 1] < 0.5 * d[k]:
            cuts.append(round(k / fps, 2))
    cuts = sorted(set(cuts))
    # 카메라 움직임이 이어진 지점은 한 경계로 본다(연속 표본은 같은 이동으로 묶음)
    events = sorted(set(cuts) | set(moves))
    bounds = [0.0] + events + [round(dur, 2)]
    segs = [(a, b) for a, b in zip(bounds, bounds[1:]) if b - a > 0]
    return cap, {"fps": fps, "width": w, "height": h, "duration_s": round(dur, 2), "cuts": cuts, "camera_moves": moves,
                 "shots": [{"start": a, "end": b, "len": round(b - a, 2)} for a, b in segs]}


def sheet(cap, info, out):
    top = sorted([s for s in info["shots"] if s["len"] >= MIN_SHOT], key=lambda s: -s["len"])[:4]
    rows = []
    for s in top:
        row = []
        for k in range(4):
            t = s["start"] + (k + 0.5) * s["len"] / 4
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, fr = cap.read()
            fr = cv2.resize(fr if ok else np.zeros((360, 640, 3), np.uint8), (480, 270))
            cv2.putText(fr, f"{s['start']:.0f}-{s['end']:.0f}s @{t:.0f}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            row.append(fr)
        rows.append(np.hstack(row))
    if rows: cv2.imwrite(str(out), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 70])
    return top


def main(ids):
    for vid in ids:
        res = SCR / f"{vid}.json"
        if res.exists(): print(vid, "skip"); continue
        try:
            path, meta = download(vid)
            cap, info = shots(path)
            top = sheet(cap, info, SCR / f"{vid}.jpg"); cap.release()
            info.update(meta=meta, original_sha256=sha256(path), bytes=path.stat().st_size, format=FMT,
                        sheet_shots=top, cut_rule={"step_s": STEP, "hsv_corr_lt": CUT_CORR,
                                                   "orb_affine_scale_gt": MOVE_SCALE, "orb_affine_shift_px640_gt": MOVE_PX})
            res.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
            print(vid, f"{info['width']}x{info['height']}", info["duration_s"], "cuts", len(info["cuts"]),
                  "longest", top[0]["len"] if top else 0)
        except Exception as e:
            (SCR / f"{vid}.error.txt").write_text(str(e), encoding="utf-8"); print(vid, "ERROR", str(e)[:200])


if __name__ == "__main__":
    main(sys.argv[1:])
