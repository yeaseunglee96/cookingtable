"""S15P31E109-399 2단계(Luna): 고른 초의 프레임을 Codex `gpt-6-luna`(reasoning medium) 헤드리스 호출로 판독한다.

Gemini 키가 결제 문제(403)로 막혀 사용자 결정(2026-11-03)으로 판독기를 Luna로 바꿨다. 지시문은 read.py와 같은
recipe-stage-events-v1 문장(정답 labels.ai.csv 생성 지시문)이고, 바꾸는 것은 해상도·호출당 프레임 수·보낼 초 목록뿐이다.
호출 방식은 -369 run_luna.py의 lean 헤드리스(`codex exec`, 도구 끔, 저장소 밖 cwd)를 따른다.
실행: python read_luna.py <clip12> [<clip12> ...] --res 720 480 --batch 9 25 64 [--seconds full] [--run pilot_luna] [--workers 6]
산출: runs/<run>/<clip>/<res>p_b<batch>_<sel>/ call_###/{prompt.txt, events.jsonl, receipt.json, parsed.json}, segments.json, receipt.json
"""
import argparse
import concurrent.futures as cf
import json
import os
import pathlib
import re
import subprocess
import time

from read import prompt  # 정답 생성과 같은 지시문

HERE = pathlib.Path(__file__).resolve().parent
CODEX = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
MODEL, EFFORT = "gpt-6-luna", "medium"
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
def _known_features():
    """설치된 codex가 아는 기능만 끈다(-369 목록 중 이 버전에 없는 이름은 --disable 하면 실행이 실패함)."""
    out = subprocess.run(["node", str(CODEX), "features", "list"], capture_output=True, text=True, encoding="utf-8").stdout
    return {l.split()[0] for l in out.splitlines() if l.split() and "removed" not in l}


LEAN_DISABLE = tuple(f for f in LEAN_DISABLE if f in _known_features())
QUOTA = re.compile(r"rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|\b401\b|\b429\b", re.I)


def first_json(text):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    value, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
    return value


def ask(folder, seconds, frames_dir, res):
    done = folder / "receipt.json"
    if done.exists():
        rec = json.loads(done.read_text(encoding="utf-8"))
        if rec.get("ok"):
            return rec
        done.rename(folder / f"receipt.failed-{int(done.stat().st_mtime)}.json")
    folder.mkdir(parents=True, exist_ok=True)
    start, end = seconds[0], seconds[-1] + 1
    text = prompt(start, end, res) + f"\nThe attached images are, in order, the frames at t = {json.dumps(seconds)} seconds."
    if seconds != list(range(start, end)):  # 사전 등록: 떨어진 초를 보낼 때만 붙이는 문장
        text += " These frames are not contiguous; follow each timestamp and keep a label until the next frame shows a change."
    images = [(frames_dir / f"{t:04d}.jpg").resolve() for t in seconds]  # codex는 저장소 밖 cwd에서 돌므로 절대 경로
    rec = codex_call(folder, text, images)
    rec.update(core=[start, end], seconds=seconds)
    done.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def codex_call(folder, text, images):
    """지시문과 이미지로 Luna를 한 번 부르고 prompt·events·parsed를 folder에 남긴다. receipt 사전을 돌려준다(저장은 호출한 쪽)."""
    images = [pathlib.Path(p).resolve() for p in images]
    missing = [p for p in images if not p.exists()]
    if missing:
        raise FileNotFoundError(f"프레임 없음: {missing[:3]}")
    folder.mkdir(parents=True, exist_ok=True)
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"
    cwd.mkdir(exist_ok=True)
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", MODEL, "--json",
            "-c", f"model_reasoning_effort={EFFORT}", "-c", f"model_instructions_file={HERE / 'lean_instructions.txt'}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    args += ["-i", *[str(p) for p in images]]  # 이 CLI는 -i 뒤에 파일을 여러 개 받는다(쉼표로 이으면 한 경로로 읽음)
    t0 = time.monotonic()
    res_ = subprocess.run(args, input=text, text=True, encoding="utf-8", capture_output=True, cwd=cwd)
    (folder / "prompt.txt").write_text(text, encoding="utf-8")
    (folder / "events.jsonl").write_text(res_.stdout, encoding="utf-8")
    if res_.stderr.strip():
        (folder / "stderr.txt").write_text(res_.stderr[-20000:], encoding="utf-8")
    events = []
    for line in res_.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in events if e.get("item", {}).get("type") == "agent_message"]
    errs = " ".join(str(e) for e in events if e.get("type") in ("error", "turn.failed")) + " " + res_.stderr
    rec = dict(images=len(images), elapsed_s=round(time.monotonic() - t0, 2),
               returncode=res_.returncode, usage=next((e.get("usage") for e in events if e.get("type") == "turn.completed"), None),
               requested_model=MODEL, reasoning_effort=EFFORT, actual_runtime_model=None,
               actual_runtime_model_missing_reason="codex exec 이벤트에 실제 모델 식별이 없음",
               quota_or_auth_error=bool(QUOTA.search(errs) and (res_.returncode != 0 or not msgs)), ok=False)
    if res_.returncode == 0 and msgs:
        try:
            parsed = first_json(msgs[-1])
            (folder / "parsed.json").write_text(json.dumps(parsed, ensure_ascii=False, indent=1), encoding="utf-8")
            rec["ok"] = bool(parsed.get("segments"))
        except (ValueError, json.JSONDecodeError) as e:
            rec["error"] = f"parse: {e}"
    return rec


def run_condition(run, clip, res, batch, sel_name, seconds):
    frames_dir = HERE / "cache" / clip / f"{res}p" / "frames"
    out = HERE / "runs" / run / clip / f"{res}p_b{batch}_{sel_name}"
    recs = []
    for i in range(0, len(seconds), batch):  # 한 조건 안의 호출은 순서대로
        rec = ask(out / f"call_{i // batch:03d}", seconds[i:i + batch], frames_dir, res)
        recs.append(rec)
        if rec.get("quota_or_auth_error"):
            break
    segs = []
    for i in range(len(recs)):
        p = out / f"call_{i:03d}" / "parsed.json"
        if p.exists():
            segs += json.loads(p.read_text(encoding="utf-8")).get("segments", [])
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in recs)
    summary = dict(clip=clip, res=res, batch=batch, selection=sel_name, frames=len(seconds), calls=len(recs),
                   ok_calls=sum(r.get("ok", False) for r in recs), quota_stop=any(r.get("quota_or_auth_error") for r in recs),
                   input_tokens=tok("input_tokens"), cached_input_tokens=tok("cached_input_tokens"),
                   output_tokens=tok("output_tokens"), reasoning_output_tokens=tok("reasoning_output_tokens"),
                   elapsed_s=round(sum(r.get("elapsed_s", 0) for r in recs), 1), requested_model=MODEL, reasoning_effort=EFFORT)
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "receipt.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def code_sha():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="+")
    ap.add_argument("--res", type=int, nargs="+", default=[720, 480])
    ap.add_argument("--batch", type=int, nargs="+", default=[9, 25, 64])
    ap.add_argument("--seconds", nargs="+", default=["full"],
                    help="full 또는 선택 파일(JSON {clip: [초...]}). 파일 이름(확장자 뺀)이 조건 이름이 된다")
    ap.add_argument("--run", default="pilot_luna")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    sha = code_sha()
    sels = {"full": None} if a.seconds == ["full"] else {pathlib.Path(p).stem: json.loads(pathlib.Path(p).read_text()) for p in a.seconds}
    jobs = []
    for clip in a.clips:
        n = len(list((HERE / "cache" / clip / f"{a.res[0]}p" / "frames").glob("*.jpg")))
        for name, sel in sels.items():
            seconds = list(range(n)) if sel is None else sorted(t for t in sel[clip] if t < n)
            jobs += [(a.run, clip, r, b, name, seconds) for r in a.res for b in a.batch]
    left = {c: sum(j[1] == c for j in jobs) for c in a.clips}
    done = {c: [] for c in a.clips}
    with cf.ThreadPoolExecutor(a.workers) as ex:  # 영상·조건을 모두 한 풀에서 동시에, 영상 하나가 끝나면 알린다
        futs = {ex.submit(run_condition, *j): j for j in jobs}
        for fut in cf.as_completed(futs):
            s = fut.result()
            s["code_sha"] = sha
            out = HERE / "runs" / a.run / s["clip"] / f"{s['res']}p_b{s['batch']}_{s['selection']}" / "receipt.json"
            out.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            clip = s["clip"]
            done[clip].append(s)
            if len(done[clip]) == left[clip]:
                print(f"VIDEO_DONE {clip} ok_calls={sum(x['ok_calls'] for x in done[clip])}/{sum(x['calls'] for x in done[clip])} "
                      f"({sum(len(v) == left[k] for k, v in done.items())}/{len(a.clips)})", flush=True)
            if s["quota_stop"]:
                print("STOP: quota/auth — 남은 작업을 취소합니다", flush=True)
                for f in futs:
                    f.cancel()
                break


if __name__ == "__main__":
    main()
