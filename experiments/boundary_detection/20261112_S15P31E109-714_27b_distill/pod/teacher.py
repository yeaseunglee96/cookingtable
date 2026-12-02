"""선생 설정(느리지만 정확한 27B)으로 사진 판독 줄을 만든다. 외부 API를 부르지 않는다(127.0.0.1의 vLLM만).

선생 설정(PREREG 2절): 같은 Qwen3.5-27B, 생각 켬, 묶음 사진 대신 사진 한 장씩 원래 크기(앱 휴대폰 사진, 긴 변 1280)로,
한 번에 12장. 지시문은 앱 판독 지시문(lean + prompt_v4f_e3)을 그대로 쓰고, 묶음 사진을 설명하는 머리말만 "한 장씩"으로 바꾼다.
답 형식은 앱과 같다: {"seconds": [{"t","verb","object","desc"}]}. 한 묶음의 줄이 그 묶음 사진 수의 절반 미만이면 한 번만 다시 부른다(seed+1).
python teacher.py --data <frames 폴더와 manifest.json이 있는 곳> --out <결과 폴더> [--videos a,b] [--workers 48]
결과: <out>/<영상>.json (rows: 시각순 줄, calls: 묶음마다 토큰·시간·끝난 이유)
"""
import argparse, base64, concurrent.futures as cf, json, pathlib, sys, threading, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402

PER_CALL = 12
GEN = dict(temperature=0.6, top_p=0.95, top_k=20, max_tokens=16000)


def head(n):
    return (f"The {n} frames are attached as {n} separate images in time order. The text line just before each image gives "
            "its timestamp in seconds.\n\n")


def prompt(times):
    return app_flow.LEAN + "\n\n" + head(len(times)) + app_flow.READ.replace("{N}", str(len(times))).replace("{EVERY}", "3").replace(
        "{TIMESTAMPS}", ", ".join(str(t) for t in times))


def ask(port, frames, seed):
    content = []
    for t, b in frames:
        content.append({"type": "text", "text": f"Frame at {t} s:"})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}})
    content.append({"type": "text", "text": prompt([t for t, _ in frames])})
    body = dict(model="q27", messages=[{"role": "user", "content": content}], seed=seed, chat_template_kwargs={"enable_thinking": True}, **GEN)
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=3600) as r:
        j = json.loads(r.read().decode())
    m = j["choices"][0]["message"]; u = j.get("usage") or {}
    text = m.get("content") or ""
    return text, dict(in_tokens=u.get("prompt_tokens"), out_tokens=u.get("completion_tokens"), finish=j["choices"][0].get("finish_reason"),
                      s=round(time.monotonic() - t0, 2), reasoning_chars=len(m.get("reasoning_content") or m.get("reasoning") or ""))


def chunk_job(port, v, k, frames):
    times = [t for t, _ in frames]; calls = []; rows = []
    for attempt in range(2):
        try:
            text, meta = ask(port, frames, seed=attempt)
            lab = app_flow.last_json(text)
            rows = [r for r in app_flow.rows_of(lab) if app_flow._as_int(r.get("t")) in times]
            calls.append(dict(chunk=k, attempt=attempt, ok=lab is not None, rows=len(rows), **meta))
        except Exception as e:
            calls.append(dict(chunk=k, attempt=attempt, ok=False, err=f"{type(e).__name__}: {e}"[:300])); rows = []
        if len(rows) >= len(times) // 2 and len(rows) > 0:
            break
    return v, k, rows, calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--videos", default=""); ap.add_argument("--workers", type=int, default=48); ap.add_argument("--port", type=int, default=8100)
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    man = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"]
    vids = [v for v in (a.videos.split(",") if a.videos else list(man)) if not (out / f"{v}.json").exists()]
    jobs = []
    for v in vids:
        fr = [(t, (data / "frames" / v / f"{t}.jpg").read_bytes()) for t in man[v]["times"]]
        jobs += [(v, k, fr[i:i + PER_CALL]) for k, i in enumerate(range(0, len(fr), PER_CALL))]
    left = {v: sum(1 for j in jobs if j[0] == v) for v in vids}
    got = {v: [] for v in vids}; lock = threading.Lock(); t0 = time.time()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for f in cf.as_completed([ex.submit(chunk_job, a.port, *j) for j in jobs]):
            v, k, rows, calls = f.result()
            with lock:
                got[v].append((k, rows, calls)); left[v] -= 1
                if left[v] == 0:
                    parts = sorted(got[v], key=lambda x: x[0])
                    rr = sorted([r for _, rows_, _ in parts for r in rows_], key=lambda r: app_flow._as_int(r.get("t")))
                    seen, uniq = set(), []
                    for r in rr:
                        t = app_flow._as_int(r.get("t"))
                        if t not in seen:
                            seen.add(t); uniq.append(dict(t=t, verb=str(r.get("verb", "") or ""), object=str(r.get("object", "") or ""), desc=str(r.get("desc", "") or "")))
                    res = dict(video=v, setting="teacher: thinking on, single frames full size (<=1280), 12 per call", gen=GEN, n_frames=len(man[v]["times"]),
                               rows=uniq, coverage=len(uniq) / max(1, len(man[v]["times"])), calls=[c for _, _, cs in parts for c in cs])
                    (out / f"{v}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                    print(v, len(uniq), "/", len(man[v]["times"]), f"{time.time() - t0:.0f}s", flush=True)
    (out / "_phase.json").write_text(json.dumps(dict(videos=len(vids), calls=len(jobs), wall_s=round(time.time() - t0, 1))), encoding="utf-8")


if __name__ == "__main__":
    main()
