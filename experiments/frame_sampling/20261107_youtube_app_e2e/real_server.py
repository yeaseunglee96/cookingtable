"""실제 app-service(Anthropic API, READ_ENABLED)에 앱과 같은 요청을 보낸다: POST /api/app/v1/read/steps (multipart).

python real_server.py <work_dir> <owner_uuid> <id> [...]
- 앱(readserve.ts)처럼 readEvery(n) 간격의 장면을 480px JPEG 0.75로 보내고 seconds·dish·record_id·every·t·image를 붙인다.
- 장면 출처: YouTube 클립은 남겨 둔 3초 장면(640px)을 480px로 줄여 쓴다(클립은 지웠음 — 원래 앱 장면과 압축이 한 번 더 다름).
  회사 원본은 메인 작업 폴더의 LFS 원본에서 ffmpeg로 해당 초를 뽑는다.
- 응답을 앱 판정(judge.ts)과 제안 판정(judge_proposed.ts)에 넣는다. 결과: <work_dir>/runs/real_server/<id>/
"""
import io, json, math, pathlib, shutil, subprocess, sys, time, uuid
import urllib.request
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
W, OWNER, IDS = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
REPO_MAIN = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")
BASE = "http://127.0.0.1:8010/api/app/v1"
man = json.loads((HERE / "pod" / "frames_manifest_run3.json").read_text(encoding="utf-8"))["clips"]
sel = {v["id"]: v for v in json.loads((HERE / "selection.json").read_text(encoding="utf-8"))["videos"] if v["status"] == "accepted"}


def read_every(n):   # readsteps.ts readEvery
    e = max(3, math.ceil(n / 160 / 3) * 3); return e if e <= 12 else 0


def frame_bytes(cid, t):
    m = man[cid]
    if m["set"] == "youtube":
        t3 = int(round(t / 3) * 3)
        im = Image.open(W / "report_frames" / "frames" / cid / f"{t3:05d}.jpg").convert("RGB")
    else:
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(REPO_MAIN / m["repo_path"]), "-frames:v", "1", "-f", "image2pipe",
                            "-vcodec", "png", "-"], capture_output=True, check=True)
        im = Image.open(io.BytesIO(p.stdout)).convert("RGB")
    im = im.resize((480, round(480 * im.height / im.width)))
    b = io.BytesIO(); im.save(b, "JPEG", quality=75); return b.getvalue()


def multipart(fields, files):
    bd = "----yte2e" + uuid.uuid4().hex; out = io.BytesIO()
    for k, v in fields:
        out.write(f"--{bd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    for name, fname, data in files:
        out.write(f"--{bd}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{fname}\"\r\nContent-Type: image/jpeg\r\n\r\n".encode())
        out.write(data); out.write(b"\r\n")
    out.write(f"--{bd}--\r\n".encode()); return out.getvalue(), bd


for cid in IDS:
    out = W / "runs" / "real_server" / cid; out.mkdir(parents=True, exist_ok=True)
    if (out / "server.json").exists(): print("skip", cid); continue
    n = int(man[cid]["seconds"]); every = read_every(n)
    dish = sel[cid]["dish"] if cid in sel else man[cid].get("dish", "")
    times = [t for t in (i * every for i in range(math.ceil(n / every))) if t < n]
    t0 = time.time(); imgs = [frame_bytes(cid, t) for t in times]; prep = time.time() - t0
    fields = [("seconds", n), ("dish", dish), ("record_id", f"yte2e-{cid}"), ("every", every)] + [("t", t) for t in times]
    body, bd = multipart(fields, [("image", f"t{t}.jpg", b) for t, b in zip(times, imgs)])
    req = urllib.request.Request(BASE + "/read/steps", data=body, method="POST",
                                 headers={"X-Owner-Id": OWNER, "Content-Type": f"multipart/form-data; boundary={bd}"})
    t1 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=600) as r: resp = json.loads(r.read().decode("utf-8")); code = r.status
    except urllib.error.HTTPError as e:
        resp = {"error": e.read().decode("utf-8", "replace")[:500]}; code = e.code
    wall = time.time() - t1
    srv = dict(video=cid, dish=dish, seconds=n, every=every, sent=len(times), readings=resp.get("readings", []), recipe=resp.get("recipe", []),
               ko=resp.get("ko", []), ok=resp.get("ok"), reason=resp.get("reason"), model=resp.get("model"), effort=resp.get("effort"),
               http=code, timing_s=dict(frames_prep=round(prep, 2), server_round_trip=round(wall, 2)), upload_bytes=len(body), error=resp.get("error"))
    (out / "server.json").write_text(json.dumps(srv, ensure_ascii=False, indent=1), encoding="utf-8")
    npx = shutil.which("npx.cmd") or "npx"
    for ts, name in (("judge.ts", "app_outcome.json"), ("judge_proposed.ts", "proposed_outcome.json")):
        subprocess.run([npx, "-y", "tsx@4.20.6", str(HERE / ts), str(out.resolve() / "server.json"), str(out.resolve() / name)],
                       cwd=HERE.parents[2] / "apps/cooking_app", capture_output=True)
    a = json.loads((out / "app_outcome.json").read_text(encoding="utf-8"))["outcome"]
    p = json.loads((out / "proposed_outcome.json").read_text(encoding="utf-8"))["outcome"]
    print(cid, dish, f"http {code}", f"{wall:.1f}s", f"upload {len(body) // 1024}KB", "| app:", a["kind"], len(a.get("steps", [])),
          "| proposed:", p["kind"], p.get("rule") or "", len(p.get("steps", [])), flush=True)
