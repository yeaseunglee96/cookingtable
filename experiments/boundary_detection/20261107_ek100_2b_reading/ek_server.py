"""EK100 장면을 로컬 app-service(StepReader, Anthropic API)에 앱과 같은 multipart로 보낸다(추가 등록 3).

python ek_server.py <owner_uuid> [영상 ...]   (영상을 안 주면 개발+잠금 58편)
- 간격: 앱 readsteps.ts readEvery(n). 장면: local-data/ek100_work/frames_1fps_448/<영상>/<초>.jpg 그대로.
- 결과: runs/sonnet_app_raw/<영상>/server.json(응답 전체), runs/sonnet_app/<영상>/labels.json(readings → t·verb·object·desc)
"""
import io, json, math, pathlib, sys, time, uuid
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
FR = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work/frames_1fps_448")
BASE = "http://127.0.0.1:8010/api/app/v1"
man = json.loads((HERE / "pod" / "ek_manifest.json").read_text(encoding="utf-8"))["clips"]
OWNER, IDS = sys.argv[1], (sys.argv[2:] or list(man))


def read_every(n):   # apps/cooking_app readsteps.ts readEvery
    e = max(3, math.ceil(n / 160 / 3) * 3); return e if e <= 12 else 0


def multipart(fields, files):
    bd = "----ek2b" + uuid.uuid4().hex; out = io.BytesIO()
    for k, v in fields:
        out.write(f"--{bd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    for name, fname, data in files:
        out.write(f"--{bd}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{fname}\"\r\nContent-Type: image/jpeg\r\n\r\n".encode())
        out.write(data); out.write(b"\r\n")
    out.write(f"--{bd}--\r\n".encode()); return out.getvalue(), bd


def one(v):
    raw = HERE / "runs" / "sonnet_app_raw" / v; raw.mkdir(parents=True, exist_ok=True)
    if (raw / "server.json").exists():
        return json.loads((raw / "server.json").read_text(encoding="utf-8"))
    n = int(man[v]["seconds"]); every = read_every(n)
    times = [t for t in range(0, n, every) if (FR / v / f"{t:05d}.jpg").exists()]
    imgs = [(FR / v / f"{t:05d}.jpg").read_bytes() for t in times]
    fields = [("seconds", n), ("dish", ""), ("record_id", f"ek2b-{v}"), ("every", every)] + [("t", t) for t in times]
    body, bd = multipart(fields, [("image", f"t{t}.jpg", b) for t, b in zip(times, imgs)])
    req = urllib.request.Request(BASE + "/read/steps", data=body, method="POST",
                                 headers={"X-Owner-Id": OWNER, "Content-Type": f"multipart/form-data; boundary={bd}"})
    t1 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            resp = json.loads(r.read().decode("utf-8")); code = r.status
    except urllib.error.HTTPError as e:
        resp = {"error": e.read().decode("utf-8", "replace")[:500]}; code = e.code
    srv = dict(video=v, seconds=n, every=every, sent=len(times), http=code, wall_s=round(time.time() - t1, 2), upload_bytes=len(body), **resp)
    (raw / "server.json").write_text(json.dumps(srv, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = [dict(t=int(r["t"]), verb=(r.get("verb") or "none"), object=(r.get("object") or ""), desc=r.get("desc") or "")
            for r in resp.get("readings", []) if "t" in r]
    if rows:
        d = HERE / "runs" / "sonnet_app" / v; d.mkdir(parents=True, exist_ok=True)
        (d / "labels.json").write_text(json.dumps(sorted(rows, key=lambda x: x["t"]), ensure_ascii=False), encoding="utf-8")
    print(v, man[v]["split"], f"http {code}", f"{srv['wall_s']}s", f"sent {len(times)} every {every}", "rows", len(rows), resp.get("model"), resp.get("effort"),
          (resp.get("error") or "")[:120], flush=True)
    return srv


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, IDS))
