"""D26 서빙 실측: vLLM OpenAI 호환 서버에 34편 프레임을 실제 요청처럼 보낸다(모델 서버까지만, 앱 업로드·관문·Sonnet 묶기 제외).

python serve_test.py --manifest frames_manifest.json --url http://127.0.0.1:8000 --model ep2 --levels 1,2,4,8,16 --seconds 300 --out out/serve_bf16.json
- 영상 1편 = 3초 간격 장면을 8장씩 나눈 창을 순서대로 한 요청씩(448px, orig 지시문, temperature 0, 응답 최대 1024토큰).
- 동시 수 N = 영상을 동시에 처리하는 작업자 수. 작업자는 제한 시간 안에서 다음 영상을 계속 집는다(시작한 영상은 끝까지 처리).
- 기록: 영상별 벽시계 시간과 영상 길이, 창별 지연, 실패 수, 처리량(영상 초/벽시계 초). 실패율이 1%를 넘으면 그 위 수준은 돌리지 않는다.
"""
import argparse, base64, io, json, pathlib, random, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "c435"))
import requests  # noqa: E402
import vlm_read as vr  # noqa: E402

PROMPT = (HERE / "prompt_read_orig.txt").read_text(encoding="utf-8")


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 3) if xs else None


def build(man):
    videos = {}
    for v, m in man.items():
        ts = list(range(0, m["seconds"], 3)); reqs = []
        for i in range(0, len(ts), 8):
            part = ts[i:i + 8]; imgs = []
            for t in part:
                b = io.BytesIO(); vr.frame(v, t, 448).save(b, "JPEG", quality=90)
                imgs.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}})
            lay = "\n".join(f"Image {k + 1}: second {t}" for k, t in enumerate(part))
            reqs.append(imgs + [{"type": "text", "text": PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", "3")}])
        videos[v] = dict(seconds=m["seconds"], reqs=reqs)
    return videos


def call(url, model, content):
    t0 = time.monotonic()
    try:
        r = requests.post(url + "/v1/chat/completions", timeout=300, json=dict(model=model, temperature=0, max_tokens=1024, seed=0,
                          messages=[{"role": "user", "content": content}], chat_template_kwargs={"enable_thinking": False}))
        ok = r.status_code == 200
        err = None if ok else r.text[:200]
    except Exception as e:
        ok, err = False, repr(e)[:200]
    return ok, time.monotonic() - t0, err


def level(videos, url, model, n, seconds, seed):
    names = list(videos); random.Random(seed).shuffle(names)
    lock = threading.Lock(); idx = [0]; rows, lat = [], []; fails = []
    start = time.monotonic(); deadline = start + seconds

    def work(_):
        while time.monotonic() < deadline:
            with lock:
                v = names[idx[0] % len(names)]; idx[0] += 1
            t0 = time.monotonic(); okv = True
            for c in videos[v]["reqs"]:
                ok, dt, err = call(url, model, c)
                with lock:
                    lat.append(dt)
                    if not ok:
                        fails.append(err)
                okv = okv and ok
            with lock:
                rows.append(dict(video=v, video_s=videos[v]["seconds"], wall_s=round(time.monotonic() - t0, 3), ok=okv))

    with ThreadPoolExecutor(n) as ex:
        list(ex.map(work, range(n)))
    wall = time.monotonic() - start
    walls = [r["wall_s"] for r in rows if r["ok"]]
    per_min = [r["wall_s"] / (r["video_s"] / 60) for r in rows if r["ok"]]
    return dict(concurrency=n, wall_s=round(wall, 1), videos=len(rows), requests=len(lat), failures=len(fails), fail_rate=round(len(fails) / max(1, len(lat)), 4),
                sample_errors=fails[:3], video_wall_median=pct(walls, 50), video_wall_p95=pct(walls, 95), wall_per_video_min_median=pct(per_min, 50), wall_per_video_min_p95=pct(per_min, 95),
                request_median=pct(lat, 50), request_p95=pct(lat, 95), throughput_video_s_per_s=round(sum(r["video_s"] for r in rows if r["ok"]) / wall, 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--levels", default="1,2,4,8,16")
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--out", required=True)
    ap.add_argument("--load-s", type=float, default=None)
    a = ap.parse_args()
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    t0 = time.monotonic(); videos = build(man); prep = time.monotonic() - t0
    res = dict(model=a.model, load_s=a.load_s, prep_s=round(prep, 1), videos=len(videos), levels=[])
    out = pathlib.Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    for n in [int(x) for x in a.levels.split(",")]:
        r = level(videos, a.url, a.model, n, a.seconds, seed=n)
        res["levels"].append(r); print(json.dumps(r, ensure_ascii=False), flush=True)
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        if r["fail_rate"] > 0.01:
            res["stopped_at"] = n; out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8"); break


if __name__ == "__main__":
    main()
