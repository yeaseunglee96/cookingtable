"""마디 4-9 네 길 실행. 마디 4-7의 run_c.py(기준 길)를 길마다 모델·생각 수준·사진 간격만 바꿔 그대로 따른다.

길(PREREG.md 3절):
  a  판독·단계 묶기·한국어 모두 claude-haiku-5-5, effort medium
  b  모두 claude-sonnet-5-5, effort low (claude -p --effort 의 가장 낮은 값)
  c  모두 claude-sonnet-5-5, effort medium, 사진을 6초마다(같은 3초 사진 가운데 t가 6의 배수인 것, 최대 80장), 묶음 사진은 다시 만듦
  d  판독만 claude-haiku-5-5(effort medium), 단계 묶기·한국어는 claude-sonnet-5-5(effort medium)
구독 로그인 `claude -p`만 쓴다. 자식 프로세스 환경에서 ANTHROPIC_API_KEY·ANTHROPIC_AUTH_TOKEN을 지운다.
python run_708.py <data 폴더(data.tar를 푼 곳)> <결과 폴더> --path a|b|c|d [--workers 4] [--limit N]
끝난 영상은 건너뛴다. <결과 폴더>/STOP 파일이 있으면 새 영상을 시작하지 않는다(5시간 한도 90% 대비).
"""
import argparse, base64, concurrent.futures as cf, hashlib, json, os, pathlib, subprocess, sys, time

ME = pathlib.Path(__file__).resolve().parent
P701 = ME.parent / "20261112_S15P31E109-701_apifree_pipeline"
sys.path.insert(0, str(P701 / "pod"))
import app_flow as A  # noqa: E402  (4-7 그대로, 고치지 않음)

ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
SON, HAI = "claude-sonnet-5-5", "claude-haiku-5-5"
PATHS = {  # (판독 모델, 판독 effort, 뒤 두 단계 모델, 뒤 두 단계 effort, 사진 간격)
    "a": (HAI, "medium", HAI, "medium", 3),
    "b": (SON, "low", SON, "low", 3),
    "c": (SON, "medium", SON, "medium", 6),
    "d": (HAI, "medium", SON, "medium", 3),
}
MAX_FRAMES = {3: 160, 6: 80}


def make_ask(model, effort):
    def ask(images, prompt):
        try:
            return _ask(images, prompt, effort)
        except RuntimeError as e:
            # PREREG 3절: CLI가 이 모델에 --effort를 거부하면(오류 글에 effort가 있으면) 같은 호출을 --effort 없이 한 번 다시 한다.
            if effort and "effort" in str(e).lower():
                return _ask(images, prompt, None)
            raise

    def _ask(images, prompt, effort):
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b).decode()}} for b in images]
        msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
        r = subprocess.run(["claude", "-p", "--model", model] + (["--effort", effort] if effort else []) + ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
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
        mu = res.get("modelUsage") or {}
        return res.get("result") or "", dict(model=list(mu.keys()), requested=model, effort=effort, cost_usd_list=res.get("total_cost_usd"),
                                             in_tokens=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                                             out_tokens=u.get("output_tokens"), api_ms=res.get("duration_api_ms"), model_usage=mu)
    return ask


def inputs(v, m, data, every):
    """(times, 묶음 사진들). 3초 길은 4-7이 만든 묶음 사진 그대로, 6초 길은 같은 3초 사진에서 t%6==0만 골라 app_flow.sheets로 다시 묶는다."""
    if every == 3:
        return m["times"], [(data / "sheets" / v / f"{k}.jpg").read_bytes() for k in range(m["n_sheets"])]
    times = [t for t in m["times"] if t % every == 0][:MAX_FRAMES[every]]
    fr = [(t, (data / "frames" / v / f"{t}.jpg").read_bytes()) for t in times]
    return times, A.sheets(fr)


def one(v, m, data, out, path):
    p = out / f"{v}.json"
    if p.exists() or (out / "STOP").exists():
        return
    rm, re_, tm, te, every = PATHS[path]
    ask_r, ask_t = make_ask(rm, re_), make_ask(tm, te)
    calls = []; t0 = time.monotonic(); s = time.time()
    times, sh = inputs(v, m, data, every)
    lab = A.call(ask_r, "read", sh, A.read_prompt(times, len(sh), every), calls)
    r = A.after_read(ask_t, A.rows_of(lab), len(times), m["seconds"], every, calls)
    r.update(calls=calls, timing=dict(total_s=round(time.monotonic() - t0, 2)), n_frames=len(times), n_sheets=len(sh), seconds=m["seconds"], every=every,
             video=v, path=path, setting=dict(read=[rm, re_], text=[tm, te], every=every), started=s, ended=time.time(), complete=A.complete(r),
             sheets_sha256=hashlib.sha256(b"".join(sh)).hexdigest())
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path, v, r["state"], r["timing"]["total_s"], len(calls), flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("out"); ap.add_argument("--path", required=True, choices=list(PATHS))
    ap.add_argument("--workers", type=int, default=4); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(); data, out = pathlib.Path(a.data), pathlib.Path(a.out) / a.path; out.mkdir(parents=True, exist_ok=True)
    man = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["videos"]
    ref = json.loads((P701 / "runs/20261112_run1/input_manifest.json").read_text(encoding="utf-8"))["videos"]
    bad = [v for v in man if man[v].get("frames_sha256") != ref[v].get("frames_sha256")]
    assert not bad, f"입력 사진이 4-7과 다름: {bad}"
    vids = list(man)[: a.limit] if a.limit else list(man)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda v: one(v, man[v], data, out, a.path), vids))


if __name__ == "__main__":
    main()
