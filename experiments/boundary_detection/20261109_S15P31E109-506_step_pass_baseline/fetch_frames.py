"""selection72.json의 GoPro 360p 영상을 받아 1초 프레임(짧은 변 360 유지, 가로 448 이하)만 남기고 영상은 지운다. 합계 15GB를 넘으면 멈춘다.
python fetch_frames.py <작업 폴더>"""
import concurrent.futures as cf, json, pathlib, subprocess, sys, threading

HERE = pathlib.Path(__file__).resolve().parent; W = pathlib.Path(sys.argv[1]); S = json.loads((HERE / "selection72.json").read_text(encoding="utf-8")); V = W / "videos"; F = W / "frames_1fps"; V.mkdir(parents=True, exist_ok=True); F.mkdir(parents=True, exist_ok=True)
lock = threading.Lock(); total = [0]; LIMIT = 15e9


def one(x):
    r = x["recording_id"]; out = F / r
    if (out / "_done.json").exists():
        return r, "skip", 0
    with lock:
        if total[0] > LIMIT:
            return r, "over_limit", 0
    v = V / f"{r}.mp4"; got = subprocess.run(["curl", "-sSL", "--fail", "--retry", "3", "-m", "1800", "-A", "research-client", "-o", str(v), x["url"]], capture_output=True, text=True)
    if got.returncode or not v.exists():
        return r, "download_failed:" + got.stderr[-120:], 0
    size = v.stat().st_size
    with lock:
        total[0] += size
    out.mkdir(exist_ok=True)
    ff = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(v), "-vf", "fps=1:round=near,scale='min(448,iw)':-2", "-q:v", "4", "-start_number", "0", "-y", str(out / "%05d.jpg")], capture_output=True, text=True)
    n = len(list(out.glob("*.jpg")))
    if ff.returncode or n == 0:
        return r, "ffmpeg_failed:" + ff.stderr[-120:], size
    (out / "_done.json").write_text(json.dumps(dict(frames=n, bytes=size))); v.unlink()
    return r, f"ok frames={n}", size


with cf.ThreadPoolExecutor(6) as p:
    rs = list(p.map(one, S))
for r in rs:
    print(r, flush=True)
print("bytes", sum(r[2] for r in rs), "done", sum(r[1].startswith(("ok", "skip")) for r in rs), "of", len(S))
