"""Luna(gpt-6-luna, codex exec)와 Opus(claude-opus-5-5 생각 수준 medium, claude -p)로 구간 대표 사진의 재료 이름을 읽는다.

python read_api.py luna|opus free_448 free_1280 list pick_448 pick_1280   → runs/<읽는 쪽>/<갈래>.jsonl, summary.json
지시문·사진·구간은 common.py 그대로. 한 번 부를 때 사진 1장(list만 25장). 이미 받은 줄은 다시 부르지 않는다.
Luna 호출 방식은 S15P31E109-402 loop.py의 ask(도구 끈 codex exec)를 따랐다. 키는 다루지 않는다(각 CLI의 로그인 사용).
"""
import base64, json, os, pathlib, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from common import *

WHO = sys.argv[1]
OUT = HERE / "runs" / WHO; OUT.mkdir(parents=True, exist_ok=True)
SYS = "You label frames from cooking videos. Look only at the attached images and the user message. Do not run commands, do not use tools, do not read files. Reply with exactly the JSON the user asks for and nothing else."
CWD = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"; CWD.mkdir(exist_ok=True)
LEAN = CWD / "ingr_lean_instructions.txt"; LEAN.write_text(SYS, encoding="utf-8")
CODEX = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
LOCK = threading.Lock()


def luna(paths, prompt):
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", "gpt-6-luna", "--json", "-c", f"model_instructions_file={LEAN}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    args += ["-i", ",".join(str(p) for p in paths)]
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=CWD)
    ev = []
    for line in r.stdout.splitlines():
        try:
            ev.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None)
    err = "" if msgs else (" ".join(str(e) for e in ev if e.get("type") in ("error", "turn.failed")) + r.stderr)[-400:]
    return (msgs[-1] if msgs else ""), dict(usage=usage, rc=r.returncode, err=err)


def opus(paths, prompt):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", SYS, "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", capture_output=True, cwd=CWD, shell=True)
    res = None
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    if not res or res.get("is_error"):
        return "", dict(rc=r.returncode, err=(json.dumps(res)[:300] if res else r.stderr[-300:]))
    u = res.get("usage", {})
    return res.get("result") or "", dict(rc=0, err="", cost_usd=res.get("total_cost_usd"), model=list((res.get("modelUsage") or {}).keys()),
                                         usage=dict(input=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                                                    output=u.get("output_tokens"), thinking=(u.get("output_tokens_details") or {}).get("thinking_tokens")))


ASK = dict(luna=luna, opus=opus)[WHO]
SUMP = OUT / "summary.json"
summ = json.loads(SUMP.read_text(encoding="utf-8")) if SUMP.exists() else dict(reader=WHO, arms={})


def arm(name, jobs, build, workers=4):
    p = OUT / f"{name}.jsonl"
    done = {(r["clip"], r["seg"]) for r in map(json.loads, p.read_text(encoding="utf-8").splitlines()) if r.get("text")} if p.exists() else set()
    if p.exists():  # 실패한 줄은 버리고 다시 부른다
        keep = [l for l in p.read_text(encoding="utf-8").splitlines() if json.loads(l).get("text")]
        p.write_text("".join(l + "\n" for l in keep), encoding="utf-8")
    todo = [j for j in jobs if (j["clip"], j["seg"]) not in done]
    t0 = time.time()

    def one(j):
        t1 = time.time(); paths, prompt = build(j)
        text, meta = ASK(paths, prompt)
        row = dict(j, text=text, s=round(time.time() - t1, 2), **meta)
        with LOCK, p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(one, todo))
    prev = summ["arms"].get(name, dict(calls=0, wall_s=0, fail=0))
    summ["arms"][name] = dict(calls=prev["calls"] + len(rows), wall_s=round(prev["wall_s"] + time.time() - t0, 1), fail=sum(1 for r in rows if not r["text"]), workers=workers)
    SUMP.write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, summ["arms"][name], flush=True)


J = jobs_free()
if os.environ.get("LIMIT"):
    J = J[:int(os.environ["LIMIT"])]
for name in sys.argv[2:]:
    kind, _, w = name.partition("_")
    if kind == "free":
        arm(name, J, lambda j, w=w: ([FRAMES / w / j["clip"] / f"{j['t']:05d}.jpg"], FREE))
    elif kind == "list":
        arm(name, [dict(clip=c, seg=-1) for c in ALL],
            lambda j: ([FRAMES / "448" / j["clip"] / f"{rep(a, b):05d}.jpg" for a, b in segments(j["clip"])], LIST.format(n=len(segments(j["clip"])))), workers=2)
    elif kind == "pick":
        items = {r["clip"]: parse_list(r["text"]) for r in map(json.loads, (OUT / "list.jsonl").read_text(encoding="utf-8").splitlines())}
        assert all(items.get(c) for c in ALL), "목록이 빈 영상이 있다"
        arm(name, J, lambda j, w=w: ([FRAMES / w / j["clip"] / f"{j['t']:05d}.jpg"], PICK.format(items=", ".join(items[j["clip"]]))))
