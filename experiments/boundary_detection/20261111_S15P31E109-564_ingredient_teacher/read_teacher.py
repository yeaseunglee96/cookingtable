"""Opus(claude-opus-5-5 생각 수준 medium, claude -p)로 목록·구간 판독, Luna(gpt-6-luna, codex exec)로 합의 라벨 확인.

python read_teacher.py list    → runs/opus/list.jsonl, lists.json   (영상당 1회, 구간 대표 사진 448픽셀 전부)
python read_teacher.py pick    → runs/opus/pick_1280.jsonl          (구간당 1회, 사진 1장)
python read_teacher.py check   → runs/luna/check.jsonl              (check_sample.jsonl의 60개)

이미 받은 줄은 다시 부르지 않으므로 클립이 늘면 다시 실행하면 이어진다. 호출 방식은 앞 마디 read_api.py와 같다. 키는 다루지 않는다(각 CLI의 로그인 사용).
"""
import base64, json, os, pathlib, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from common import *

SYS = "You label frames from cooking videos. Look only at the attached images and the user message. Do not run commands, do not use tools, do not read files. Reply with exactly the JSON the user asks for and nothing else."
CWD = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd_564"; CWD.mkdir(exist_ok=True)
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
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", errors="replace", capture_output=True, cwd=CWD)
    ev = []
    for line in (r.stdout or "").splitlines():
        try:
            ev.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None)
    err = "" if msgs else (" ".join(str(e) for e in ev if e.get("type") in ("error", "turn.failed")) + (r.stderr or ""))[-400:]
    return (msgs[-1] if msgs else ""), dict(usage=usage, rc=r.returncode, err=err)


def opus(paths, prompt):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", SYS, "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", errors="replace", capture_output=True, cwd=CWD, shell=True)
    res = None
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    if not res or res.get("is_error"):
        return "", dict(rc=r.returncode, err=(json.dumps(res)[:300] if res else (r.stderr or "")[-300:]))
    u = res.get("usage", {})
    return res.get("result") or "", dict(rc=0, err="", cost_usd=res.get("total_cost_usd"), model=list((res.get("modelUsage") or {}).keys()),
                                         usage=dict(input=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0), output=u.get("output_tokens")))


def arm(who, name, jobs, build, workers=4):
    out = HERE / "runs" / who; out.mkdir(parents=True, exist_ok=True)
    p = out / f"{name}.jsonl"
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []
    keep = [r for r in rows if r.get("text")]
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")   # 실패한 줄은 버리고 다시 부른다
    done = {(r["clip"], r["seg"]) for r in keep}
    todo = [j for j in jobs if (j["clip"], j["seg"]) not in done]
    ask = dict(luna=luna, opus=opus)[who]
    t0 = time.time()

    def one(j):
        t1 = time.time(); paths, prompt = build(j)
        text, meta = ask(paths, prompt)
        row = dict(j, text=text, s=round(time.time() - t1, 2), **meta)
        with LOCK, p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, todo))
    print(name, "호출", len(res), "실패", sum(1 for r in res if not r["text"]), "초", round(time.time() - t0), "정가환산", round(sum(r.get("cost_usd") or 0 for r in res), 2), flush=True)


def fr(w, c, t):
    return FRAMES / str(w) / c / f"{t:05d}.jpg"


S = segments_all()
mode = sys.argv[1]
if mode == "list":
    arm("opus", "list", [dict(clip=c, seg=-1) for c in S],
        lambda j: ([fr(LIST_SIZE, j["clip"], rep(a, b)) for a, b in S[j["clip"]]], LIST.format(n=len(S[j["clip"]]))), workers=2)
    rows = [json.loads(l) for l in (HERE / "runs/opus/list.jsonl").read_text(encoding="utf-8").splitlines()]
    L = {r["clip"]: parse_list(r["text"]) for r in rows}
    (HERE / "lists.json").write_text(json.dumps(L, ensure_ascii=False, indent=1), encoding="utf-8")
    print("빈 목록", [c for c, v in L.items() if not v["ingredients"] and not v["tools"]])
elif mode == "pick":
    L = json.loads((HERE / "lists.json").read_text(encoding="utf-8"))
    J = [dict(clip=c, seg=i, a=a, b=b, t=rep(a, b)) for c in S if c in L and (L[c]["ingredients"] or L[c]["tools"]) for i, (a, b) in enumerate(S[c])]
    if os.environ.get("LIMIT"):
        J = J[:int(os.environ["LIMIT"])]
    arm("opus", f"pick_{OPUS_SIZE}", J, lambda j: ([fr(OPUS_SIZE, j["clip"], j["t"])], PICK.format(items=items_text(L[j["clip"]]))))
elif mode == "check":
    J = [json.loads(l) for l in (HERE / "check_sample.jsonl").read_text(encoding="utf-8").splitlines()]
    arm("luna", "check", J, lambda j: ([fr(OPUS_SIZE, j["clip"], j["t"])], CHECK.format(name=j["label"])))
