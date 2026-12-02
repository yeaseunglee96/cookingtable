"""마디 4-21 판독 호출. 앱 판독 지시문(4-7 app_flow.READ, LEAN)을 낱장 사진에 맞게 머리말만 바꿔 Sonnet에 보낸다.

길(PREREG.md 3절): a = s1280 낱장(720 길), b = s1920 낱장(1080 길, 원본 짧은 변 1080 이상인 영상만), c = s448 낱장.
모델 claude-sonnet-5-5, --effort medium, 구독 `claude -p`(4-9 run_708.py와 같은 호출. ANTHROPIC_API_KEY·ANTHROPIC_AUTH_TOKEN을 지운 환경).
한 호출에 최대 40장. 사진이 40장을 넘으면 K = ceil(n/40)개 호출로 고르게 나눈다(앞 조각부터 한 장씩 더 받음).
조각 k>1에는 같은 영상의 앞 조각들이 돌려준 줄 전부를 "t | verb | object" 줄로 머리말에 넣어 같은 재료 이름을 이어 쓰게 한다.
메시지 안에서는 사진마다 바로 앞에 "Frame at t s" 글 한 줄을 두고 사진을 시각 순으로 붙인다(4-7 묶음 사진의 노란 시각 글씨 대신).
python run_730.py <frames 폴더> <결과 폴더> --path a|b|c [--workers 4] [--limit N]   (끝난 영상은 건너뜀, <결과>/<길>/STOP이면 새 영상을 시작하지 않음)
"""
import argparse, base64, concurrent.futures as cf, json, math, os, pathlib, subprocess, sys, time

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-701_apifree_pipeline" / "pod"))
import app_flow as A  # noqa: E402  (4-7 그대로, 고치지 않음)

ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
MODEL, EFFORT, PER_CALL = "claude-sonnet-5-5", "medium", 40
PATHS = {"a": "s1280", "b": "s1920", "c": "s448"}


def ask(content):
    msg = {"type": "user", "message": {"role": "user", "content": content}}
    r = subprocess.run(["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", A.LEAN, "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", errors="replace", capture_output=True, env=ENV, shell=True)
    res = None
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    if not res or res.get("is_error"):
        raise RuntimeError("claude -p 실패: " + (json.dumps(res)[:300] if res else (r.stderr or "")[-300:]))
    u = res.get("usage", {})
    return res.get("result") or "", dict(model=list((res.get("modelUsage") or {}).keys()), effort=EFFORT, cost_usd_list=res.get("total_cost_usd"),
                                         in_tokens=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                                         out_tokens=u.get("output_tokens"), api_ms=res.get("duration_api_ms"), model_usage=res.get("modelUsage"))


def split(times):
    k = math.ceil(len(times) / PER_CALL); q, r = divmod(len(times), k); out = []; i = 0
    for j in range(k):
        n = q + (1 if j < r else 0); out.append(times[i:i + n]); i += n
    return out


def prompt(chunk, j, K, prev):
    head = (f"The {len(chunk)} frames are attached as {len(chunk)} separate images in time order; the text line right before each image gives its timestamp in seconds.\n\n")
    if j > 0:
        head += (f"This is part {j + 1} of {K} of the same video. For continuity, here are the rows already returned for the earlier parts of this video "
                 "(t | verb | object). Reuse exactly the same object words for the same items:\n" + "\n".join(prev) + "\n\n")
    return A.LEAN + "\n\n" + head + A.READ.replace("{N}", str(len(chunk))).replace("{EVERY}", "3").replace("{TIMESTAMPS}", ", ".join(str(t) for t in chunk))


def one(v, m, frames, out, size):
    p = out / f"{v}.json"
    if p.exists() or (out / "STOP").exists() or size not in m["sizes"]:
        return
    chunks = split(m["times"]); calls = []; rows = []; prev = []; t0 = time.monotonic(); s = time.time(); nbytes = 0
    for j, ch in enumerate(chunks):
        content = []
        for t in ch:
            b = (frames / size / v / f"{t}.jpg").read_bytes(); nbytes += len(b)
            content.append({"type": "text", "text": f"Frame at {t} s"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b).decode()}})
        content.append({"type": "text", "text": prompt(ch, j, len(chunks), prev)})
        got = A.call(lambda imgs, pr: ask(content), f"read{j + 1}", [], "", calls)
        rs = [r for r in A.rows_of(got) if A._as_int(r.get("t")) in set(ch)]
        rows += rs
        prev += [f"{r.get('t')} | {r.get('verb', '')} | {r.get('object', '')}" for r in rs]
    res = dict(state="ok" if len(rows) >= len(m["times"]) // 2 else "unread", readings=rows, calls=calls, timing=dict(total_s=round(time.monotonic() - t0, 2)),
               n_frames=len(m["times"]), n_calls=len(chunks), chunk_sizes=[len(c) for c in chunks], seconds=m["seconds"], video=v, size=size,
               image_size=m["sizes"][size]["size"], bytes_sent=nbytes, started=s, ended=time.time())
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(size, v, res["state"], len(rows), "/", len(m["times"]), res["timing"]["total_s"], len(calls), flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("frames"); ap.add_argument("out"); ap.add_argument("--path", required=True, choices=list(PATHS))
    ap.add_argument("--workers", type=int, default=4); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(); frames = pathlib.Path(a.frames); out = pathlib.Path(a.out) / a.path; out.mkdir(parents=True, exist_ok=True)
    man = json.loads((frames / "manifest.json").read_text(encoding="utf-8"))["videos"]
    vids = list(man)[: a.limit] if a.limit else list(man)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda v: one(v, man[v], frames, out, PATHS[a.path]), vids))


if __name__ == "__main__":
    main()
