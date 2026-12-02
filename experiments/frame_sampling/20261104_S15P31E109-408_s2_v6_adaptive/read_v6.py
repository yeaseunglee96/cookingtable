"""S15P31E109-408: 조건별로 고른 초의 사진을 Luna로 v6 판독한다. 사전 등록 5절.

-376 run_v6.label_video와 같은 흐름: 호출당 120장(시각 순서, 마지막 묶음이 12장 미만이면 앞 묶음에 붙임), 직전 6초 라벨·대상 이름 넘김(handoff), 형식이 틀리면 1회 다시 묻기.
호출은 402 run_luna.ask와 같은 lean 헤드리스(codex exec, 도구 끔, 저장소 밖 cwd, 추론 설정 지정 안 함).
다른 점: 지시문 prompt_v6_ts.txt(-376 prompt_v6.txt에서 "one every 3 seconds" 한 줄만 뺌), 이미지는 -i 뒤에 파일을 하나씩 넘김(-399 read_luna와 같음).
실행: python read_v6.py --split dev|test --run <실행ID> [--conds U1 U2 ...] [--clips a,b] [--reread] [--workers 8]
산출: runs/<run>/<clip>/<cond>/{call####_try#/(prompt.txt, events.jsonl, receipt.json), labels.json, summary.json}
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import pathlib
import re
import subprocess
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
FR = HERE / "cache" / "frames_448"
CODEX = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
MODEL, BATCH, CONTEXT_S, MIN_LAST = "gpt-6-luna", 120, 6, 12
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
QUOTA = re.compile(r"rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|\b401\b|\b429\b", re.I)
STOP = threading.Event()
PROMPT = (HERE / "prompt_v6_ts.txt").read_text(encoding="utf-8")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def first_json(text):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    value, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
    return value


def ask(folder, prompt, images):  # 402 run_luna.ask
    if STOP.is_set():
        raise RuntimeError("stopped for quota/auth")
    folder.mkdir(parents=True, exist_ok=True)
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"
    cwd.mkdir(exist_ok=True)
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", MODEL, "--json",
            "-c", f"model_instructions_file={HERE / 'lean_instructions.txt'}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    args += ["-i", *[str(p.resolve()) for p in images]]
    t0, began = time.monotonic(), now()
    res = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=cwd)
    (folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    (folder / "events.jsonl").write_text(res.stdout, encoding="utf-8")
    if res.stderr.strip():
        (folder / "stderr.txt").write_text(res.stderr[-20000:], encoding="utf-8")
    events = []
    for line in res.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    errs = " ".join(str(e) for e in events if e.get("type") in ("error", "turn.failed")) + " " + res.stderr
    msgs = [e["item"]["text"] for e in events if e.get("item", {}).get("type") == "agent_message"]
    if QUOTA.search(errs) and (res.returncode != 0 or not msgs):
        STOP.set()
    usage = next((e.get("usage") for e in events if e.get("type") == "turn.completed"), None)
    receipt = {"images": len(images), "image_files": [p.name for p in images], "started_at": began, "finished_at": now(),
               "elapsed_s": round(time.monotonic() - t0, 2), "returncode": res.returncode, "usage": usage,
               "requested_model": MODEL, "actual_runtime_model": None,
               "actual_runtime_model_missing_reason": "codex exec 이벤트에 실제 모델 식별이 없음", "quota_or_auth_error": STOP.is_set()}
    value = None
    if res.returncode == 0 and msgs:
        try:
            value = first_json(msgs[-1])
        except (ValueError, json.JSONDecodeError):
            receipt["parse_error"] = True
    (folder / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    return value, receipt


def norm(s):
    return " ".join(str(s or "").lower().split())


def handoff(rows):  # -376 run_v6.handoff (field = action)
    items = sorted({norm(r.get("object")) for r in rows if norm(r.get("object"))})
    recent = "\n".join(f"{int(r['t'])}s: {r.get('action')} {r.get('object') or ''} | {r.get('desc')}" for r in rows[-CONTEXT_S:])
    return ("Earlier in this same video. Item names used so far: " + (", ".join(items[-60:]) or "(none)") +
            "\nLabels for the last seconds:\n" + recent + "\n\n")


def label(out, clip, secs):  # -376 run_v6.label_video, 고른 초 목록을 받음
    if (out / "summary.json").exists():
        return json.loads((out / "summary.json").read_text(encoding="utf-8"))
    t0 = time.monotonic()
    rows, receipts = [], []
    chunks = [secs[i:i + BATCH] for i in range(0, len(secs), BATCH)]
    if len(chunks) > 1 and len(chunks[-1]) < MIN_LAST:  # 남은 몇 장만 따로 부르지 않고 앞 묶음에 붙인다(모든 조건 같은 규칙)
        last = chunks.pop(); chunks[-1] += last
    for i, part in enumerate(chunks):
        imgs = [FR / clip / f"{t:05d}.jpg" for t in part]
        stamps = json.dumps(part)
        body = PROMPT.replace("{N}", str(len(part))).replace("{TIMESTAMPS}", stamps)
        prompt = (handoff(rows) if rows else "") + body
        for attempt in range(2):
            value, rec = ask(out / f"call{i:04d}_try{attempt}", prompt, imgs)
            receipts.append(rec)
            got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
            try:
                ok = [int(round(float(r.get("t", -1)))) for r in got] == part
            except (TypeError, ValueError):
                ok = False
            if ok:
                rows += [{"t": int(round(float(r["t"]))), "action": norm(r.get("action")), "object": norm(r.get("object")),
                          "desc": r.get("desc")} for r in got]
                break
            prompt = (f"Your answer did not follow the format for timestamps {stamps}. Re-answer ONLY the JSON with exactly "
                      f"these timestamps, each with t, action, object and desc.\n\n" + body)
        else:
            rows += [{"t": t, "action": None, "object": "", "desc": None, "failed": True} for t in part]
    (out / "labels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in receipts)
    s = {"clip": clip, "cond": out.name, "frames_sent": len(secs), "seconds_labeled": len(rows),
         "failed_seconds": sum(1 for r in rows if r.get("failed")), "calls": len(receipts),
         "call_elapsed_s": [r["elapsed_s"] for r in receipts],
         "input_tokens": tok("input_tokens"), "cached_input_tokens": tok("cached_input_tokens"),
         "output_tokens": tok("output_tokens"), "reasoning_output_tokens": tok("reasoning_output_tokens"),
         "wall_s": round(time.monotonic() - t0, 1), "stopped_for_quota_or_auth": STOP.is_set()}
    if not STOP.is_set():
        (out / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["dev", "test"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--conds", nargs="+", default=["U1", "U2", "U3", "I3a2", "UI3a2"])
    ap.add_argument("--clips")
    ap.add_argument("--reread", action="store_true", help="test U1′: reread_U1 클립의 U1을 U1r 이름으로 다시 읽기")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    plan = json.loads((HERE / "selections" / f"{a.split}.json").read_text(encoding="utf-8"))
    run = HERE / "runs" / a.run
    run.mkdir(parents=True, exist_ok=True)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    cfg = {"model": MODEL, "batch": BATCH, "min_last": MIN_LAST, "context_s": CONTEXT_S, "width": 448, "split": a.split,
           "prompt_sha256": sha(HERE / "prompt_v6_ts.txt"), "lean_sha256": sha(HERE / "lean_instructions.txt"),
           "read_v6_sha256": sha(pathlib.Path(__file__)), "selection_sha256": sha(HERE / "selections" / f"{a.split}.json")}
    cp = run / "config.json"
    if cp.exists():
        old = json.loads(cp.read_text(encoding="utf-8"))
        if any(old.get(k) != v for k, v in cfg.items()):
            raise SystemExit("같은 실행 ID에 다른 조건으로 이어 붙이지 않는다")
    else:
        cp.write_text(json.dumps({**cfg, "started_at": now()}, ensure_ascii=False, indent=1), encoding="utf-8")
    jobs = []
    if a.reread:
        jobs = [(run / k / "U1r", k, plan["conds"]["U1"][k]) for k in plan["reread_U1"]]
    else:
        keep = set(a.clips.split(",")) if a.clips else None
        for nm in a.conds:
            for k, secs in plan["conds"][nm].items():
                if keep is None or k in keep:
                    jobs.append((run / k / nm, k, secs))
    jobs.sort(key=lambda j: -len(j[2]))  # 긴 작업부터
    t0 = time.monotonic()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(label, *j): j for j in jobs}
        for f in cf.as_completed(futs):
            try:
                s = f.result()
            except Exception as e:
                s = {"job": str(futs[f][0]), "exception": repr(e)}
            print(json.dumps({k: v for k, v in s.items() if k != "call_elapsed_s"}, ensure_ascii=False), flush=True)
    print(("STOP quota/auth" if STOP.is_set() else "DONE") + f" {len(jobs)} jobs {round(time.monotonic() - t0)}s", flush=True)


if __name__ == "__main__":
    main()
