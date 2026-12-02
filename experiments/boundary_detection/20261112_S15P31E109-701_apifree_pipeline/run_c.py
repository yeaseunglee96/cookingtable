"""(다) 기준 길: 지금 앱 방식(claude-sonnet-5-5, effort medium, 같은 지시문·같은 묶음 사진)을 구독 로그인 `claude -p`로 부른다.

유료 API 키를 쓰지 않도록 자식 프로세스 환경에서 ANTHROPIC_API_KEY·ANTHROPIC_AUTH_TOKEN을 지운다.
python run_c.py <prep 출력 폴더(data.tar를 푼 곳)> <결과 폴더> [--workers 4]
끝난 영상은 건너뛴다. <결과 폴더>/STOP 파일이 있으면 새 영상을 시작하지 않는다(5시간 한도 90% 대비).
"""
import argparse, base64, concurrent.futures as cf, json, os, pathlib, subprocess, sys, time

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME / "pod"))
import app_flow as A  # noqa: E402

ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}


def sonnet(images, prompt):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b).decode()}} for b in images]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-sonnet-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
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
    return res.get("result") or "", dict(model=list((res.get("modelUsage") or {}).keys()), cost_usd_list=res.get("total_cost_usd"),
                                         in_tokens=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                                         out_tokens=u.get("output_tokens"), api_ms=res.get("duration_api_ms"))


def one(v, m, data, out):
    p = out / f"{v}.json"
    if p.exists() or (out / "STOP").exists():
        return
    sh = [(data / "sheets" / v / f"{k}.jpg").read_bytes() for k in range(m["n_sheets"])]
    calls = []; t0 = time.monotonic(); s = time.time()
    lab = A.call(sonnet, "read", sh, A.read_prompt(m["times"], len(sh), m["every"]), calls)
    r = A.after_read(sonnet, A.rows_of(lab), len(m["times"]), m["seconds"], m["every"], calls)
    r.update(calls=calls, timing=dict(total_s=round(time.monotonic() - t0, 2)), n_frames=len(m["times"]), n_sheets=len(sh), seconds=m["seconds"], every=m["every"],
             video=v, phase="seq", started=s, ended=time.time(), complete=A.complete(r))
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(v, r["state"], r["timing"]["total_s"], len(calls), flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("out"); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(); data, out = pathlib.Path(a.data), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    man = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda v: one(v, man[v], data, out), list(man)))


if __name__ == "__main__":
    main()
