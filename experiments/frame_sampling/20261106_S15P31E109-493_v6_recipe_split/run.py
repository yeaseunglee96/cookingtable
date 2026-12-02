"""v6 판독 + 고친 묶기 지시문 시험 (S15P31E109-493). -470 run.py 사본에 세 가지를 더했다:
  RECIPE=v1|v2   묶기 지시문(config.recipes) · SET=explore|confirm  영상 묶음(config.videos / config.confirm)
  python run.py regroup <원본 판독 폴더>   새 판독 없이, 원본의 labels.json으로 묶기·한국어 이름만 다시 부른다
(아래는 -470 원래 설명)
앱 판독 지시문 v4f_e3 vs v6 비교 (S15P31E109-470). -432 run.py를 복사해 판독 지시문만 고를 수 있게 바꿨다.

  ARM=a_v4f_e3 python run.py read [키 ...]   또는  ARM=b_v6 python run.py read [키 ...]
  ARM=<팔> python run.py apply
  결과는 runs/<팔>/. 대조 영상(요리 아님)은 config.control, 키 nocook_graphic.

(아래는 -432 원래 설명)
앱 숏폼 단계를 판독 단계로 바꾸기 전 검증 (S15P31E109-432).

  python run.py read  [영상 키 ...]   3초 판독 → 레시피 단계 묶기 (agy 헤드리스, 영상당 2호출)
  python run.py apply                 앱 lib/readsteps.ts로 정리·거르기·대표 시각 → runs/v1/<키>/app_steps.json, results.json

지시문은 402(prompt_v4f_e3.txt, prompt_recipe.txt, lean_instructions.txt)와 바이트가 같다.
402는 Luna에 프레임을 첨부했고, 여기서는 agy가 파일을 읽으므로 프레임 12장을 시각이 찍힌 한 장(4×3)으로 묶고
"이 폴더의 sheet_*.jpg를 보라"는 안내 한 단락만 앞에 붙였다(차이는 README에 기록).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
import os
CFG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
ARM = os.environ.get("ARM", "")
assert ARM in CFG["arms"], f"ARM must be one of {list(CFG['arms'])}"
# -470 2차: RUN_TAG puts a second, complete run of both arms in runs/<tag>/<arm> (the first, Gemini, stays in runs/<arm>)
RUN = HERE / "runs" / os.environ["RUN_TAG"] / ARM if os.environ.get("RUN_TAG") else HERE / "runs" / ARM
MODEL, EVERY, WIDTH, PER_SHEET = os.environ.get("MODEL") or CFG["model"], CFG["every_s"], CFG["width"], CFG["per_sheet"]
# -470 3차: with BACKEND=claude the shared lean text ("do not read files") clashed with "open these image files", and Sonnet
# refused 5/35 (A) and 13/34 (B) answers in the 2nd run. The Claude path gets a lean text that allows Read on the listed files.
LEAN = (HERE / ("lean_instructions_claude.txt" if os.environ.get("BACKEND") == "claude" else "lean_instructions.txt")).read_text(encoding="utf-8").strip()
READ = (HERE / CFG["arms"][ARM]).read_text(encoding="utf-8")
RECIPE_ID = os.environ.get("RECIPE", "v1")
RECIPE = (HERE / CFG["recipes"][RECIPE_ID]).read_text(encoding="utf-8")
SET = os.environ.get("SET", "explore")
VIDEOS = (CFG["videos"] if SET == "explore" else CFG["confirm"]) + CFG.get("control", [])
FONT = "C:/Windows/Fonts/malgunbd.ttf"


def duration(p: pathlib.Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return float(out.stdout.strip())


def frames(video: pathlib.Path, out: pathlib.Path) -> list[int]:
    out.mkdir(parents=True, exist_ok=True)
    n = int(duration(video))
    ts = list(range(0, n, EVERY))
    if not (out / f"t{ts[-1]:05d}.jpg").exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps=1/{EVERY},scale={WIDTH}:-2",
                        "-q:v", "4", str(out / "f%05d.jpg")], check=True)
        for i, t in enumerate(ts):
            f = out / f"f{i + 1:05d}.jpg"
            if f.exists():
                f.rename(out / f"t{t:05d}.jpg")
    return [t for t in ts if (out / f"t{t:05d}.jpg").exists()]


def sheets(fdir: pathlib.Path, ts: list[int], out: pathlib.Path) -> list[str]:
    """12 frames per sheet (4 columns x 3 rows), each tile marked with its second."""
    font = ImageFont.truetype(FONT, 26)
    names = []
    for k in range(0, len(ts), PER_SHEET):
        chunk = ts[k:k + PER_SHEET]
        tiles = [Image.open(fdir / f"t{t:05d}.jpg").convert("RGB") for t in chunk]
        w, h = tiles[0].size
        sh = Image.new("RGB", (4 * w, 3 * h), "white")
        for i, (t, im) in enumerate(zip(chunk, tiles)):
            x, y = (i % 4) * w, (i // 4) * h
            sh.paste(im.resize((w, h)), (x, y))
            d = ImageDraw.Draw(sh)
            d.rectangle((x, y, x + 96, y + 34), fill=(0, 0, 0))
            d.text((x + 6, y + 2), f"{t}s", font=font, fill=(255, 255, 0))
        name = f"sheet_{k // PER_SHEET + 1:02d}.jpg"
        sh.save(out / name, quality=85)
        names.append(name)
    return names


def last_json(text: str):
    """the last JSON object that parses (a model may answer, then correct itself with a second object)"""
    dec, out, i = json.JSONDecoder(), None, 0
    while True:
        i = text.find("{", i)
        if i < 0: return out
        try:
            obj, end = dec.raw_decode(text, i)
            if isinstance(obj, dict): out = obj
            i = end
        except ValueError:
            i += 1


# -470: this PC's agy (1.5.1) does not list Sonnet 5.5, the model the app server uses, so BACKEND=claude asks Claude Code
# headless instead (claude -p --model claude-sonnet-5-5 --effort medium, only the Read tool allowed). It runs from an
# empty folder outside the repository so the project's CLAUDE.md is not loaded into every call; the sheets are named by
# their absolute paths in the prompt instead of "the current folder".
BACKEND = os.environ.get("BACKEND", "agy")
CLAUDE_MODEL, CLAUDE_EFFORT = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5"), os.environ.get("CLAUDE_EFFORT", "medium")
EMPTY = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "s15_470_claude_cwd"


def ask_claude(cwd: pathlib.Path, prompt: str, tag: str) -> tuple[dict | None, dict]:
    t0 = time.time()
    EMPTY.mkdir(exist_ok=True)
    p = subprocess.run(["claude", "-p", "--model", CLAUDE_MODEL, "--effort", CLAUDE_EFFORT, "--output-format", "json",
                        "--allowedTools", "Read", "--add-dir", str(cwd)], input=prompt, cwd=EMPTY, capture_output=True,
                       text=True, encoding="utf-8", timeout=900, shell=True)
    rec = {"tag": tag, "exit": p.returncode, "wall_s": round(time.time() - t0, 1), "backend": "claude",
           "requested_model": CLAUDE_MODEL, "effort": CLAUDE_EFFORT}
    try:
        r = json.loads(p.stdout)
        u = r.get("usage") or {}
        tot = sum(int(u.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        rec.update(status="SUCCESS" if not r.get("is_error") else "ERROR", agy_s=round((r.get("duration_ms") or 0) / 1000, 1),
                   usage=dict(input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                              cache_read_tokens=u.get("cache_read_input_tokens"), cache_creation_tokens=u.get("cache_creation_input_tokens"),
                              total_tokens=tot),
                   actual_models=list((r.get("modelUsage") or {}).keys()), cost_usd_reported=r.get("total_cost_usd"))
        (cwd / f"{tag}.response.txt").write_text(r.get("result", ""), encoding="utf-8")
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {str(e)[:200]}; stderr: {p.stderr[-300:]}"
        raise QuotaStop(rec["error"])   # no answer at all (login, model name, quota): not a reading result
    if rec["status"] != "SUCCESS":
        # an error answer (expired login, unknown model, usage limit) is not a reading result either
        (cwd / f"{tag}.error.txt").write_text(p.stdout[-2000:] + p.stderr[-2000:], encoding="utf-8")
        raise QuotaStop(f"claude error: {r.get('result', '')[:200]}")
    return last_json(r.get("result", "")), rec


# -470 2차: BACKEND=codex asks Codex exec headless the way 402 loop.ask does (gpt-6-astra, model_instructions_file =
# lean_instructions.txt, every tool off, frames attached with -i). The sheets are attached, so the prompt says so.
CODEX = pathlib.Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai/codex/bin/codex.js"
CODEX_MODEL = os.environ.get("CODEX_MODEL", "gpt-6-astra")
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
QUOTA = re.compile(r"rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|\b401\b|\b429\b", re.I)


class QuotaStop(RuntimeError):
    pass


def ask_codex(cwd: pathlib.Path, prompt: str, tag: str, images: list[pathlib.Path]) -> tuple[dict | None, dict]:
    t0 = time.time()
    EMPTY.mkdir(exist_ok=True)
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", CODEX_MODEL, "--json",
            "-c", f"model_instructions_file={HERE / 'lean_instructions.txt'}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    if images:
        args += ["-i", ",".join(str(p) for p in images)]
    res = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=EMPTY)
    events = []
    for line in res.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in events if e.get("item", {}).get("type") == "agent_message"]
    errs = " ".join(str(e) for e in events if e.get("type") in ("error", "turn.failed")) + " " + res.stderr
    u = next((e.get("usage") for e in events if e.get("type") == "turn.completed"), None) or {}
    tot = sum(int(u.get(k) or 0) for k in ("input_tokens", "output_tokens"))
    rec = {"tag": tag, "exit": res.returncode, "wall_s": round(time.time() - t0, 1), "backend": "codex", "images": len(images),
           "status": "SUCCESS" if res.returncode == 0 and msgs else "ERROR", "agy_s": round(time.time() - t0, 1),
           "usage": dict(input_tokens=u.get("input_tokens"), output_tokens=u.get("output_tokens"),
                         cache_read_tokens=u.get("cached_input_tokens"), total_tokens=tot),
           "requested_model": CODEX_MODEL, "actual_runtime_model": None,
           "actual_runtime_model_missing_reason": "codex exec 이벤트에 실제 모델 식별이 없음"}
    (cwd / f"{tag}.response.txt").write_text(msgs[-1] if msgs else "", encoding="utf-8")
    # -470 2차 fix: any call that ends without a model answer (quota, login, a CLI that rejects an option) stops the run;
    # before, an unknown --disable flag made every call exit at once and 21 videos were filed as "unread"
    if res.returncode != 0 and not msgs:
        rec["error"] = ("quota/auth: " if QUOTA.search(errs) else "tool: ") + errs.strip()[:300]
        (cwd / f"{tag}.error.txt").write_text(errs, encoding="utf-8")
        raise QuotaStop(rec["error"])   # stop the whole run: a quota failure is not a reading result
    return (last_json(msgs[-1]) if msgs else None), rec


def ask(cwd: pathlib.Path, prompt: str, tag: str, images: list[pathlib.Path] | None = None) -> tuple[dict | None, dict]:
    if BACKEND == "codex":
        return ask_codex(cwd, prompt, tag, images or [])
    if BACKEND == "claude":
        return ask_claude(cwd, prompt, tag)
    t0 = time.time()
    p = subprocess.run(["agy", "-p", prompt, "--model", MODEL, "--add-dir", str(cwd), "--output-format", "json",
                        "--print-timeout", "600s"], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    rec = {"tag": tag, "exit": p.returncode, "wall_s": round(time.time() - t0, 1)}
    try:
        r = json.loads(p.stdout)
        rec.update(status=r.get("status"), usage=r.get("usage"), agy_s=r.get("duration_seconds"))
        (cwd / f"{tag}.response.txt").write_text(r.get("response", ""), encoding="utf-8")   # raw answer, to see why a parse failed
        return last_json(r.get("response", "")), rec
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return None, rec


def log_text(rows: list[dict], n: int) -> str:
    """402 dense.log_text와 같은 줄 모양."""
    lines, cur = [], None
    for r in rows:
        # -470: v6 answers "action" (free words) where v4f_e3 answers "verb" (one of 38); the log line is the same shape
        key = (r.get("verb") or r.get("action") or "", str(r.get("object") or "").lower().strip())
        t = int(r["t"])
        if cur and cur["key"] == key and t == cur["e"]:
            cur["e"] = min(n, t + EVERY)
        else:
            if cur:
                lines.append(cur)
            cur = dict(key=key, s=t, e=min(n, t + EVERY), desc=str(r.get("desc") or ""))
    if cur:
        lines.append(cur)
    return "\n".join(f"{x['s']}-{x['e']} | {x['key'][0]} {x['key'][1]} | {x['desc']}" for x in lines)


KO = """You turn English recipe step lines into short natural Korean recipe captions for a cooking short video.
Dish: {DISH}
Steps (in order):
{LINES}
Rules: one caption per line, same order and count; 2 to 10 Korean characters each where possible; plain recipe style
ending in a verb noun form like "양파 볶기", "달걀 풀어 익히기", "치즈 넣고 섞기". Do not add steps.
Return O\nY this JSON: {"ko": [string, ...]}"""


def korean(cwd, dish, steps):
    lines = "\n".join(f"{i + 1}. {s.get('step', '')}" for i, s in enumerate(steps))
    r, rec = ask(cwd, LEAN + "\n\n" + KO.replace("{DISH}", dish).replace("{LINES}", lines), "ko")
    ko = (r or {}).get("ko", [])
    return (ko if len(ko) == len(steps) else []), rec


def fill_korean():
    for v in VIDEOS:
        f = RUN / v["key"] / "recipe.json"
        if not f.exists(): continue
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("steps_ko"): continue
        r["steps_ko"], rec = korean(RUN / v["key"] / "work", v["dish"], r["steps"]); r["calls"].append(rec)
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8"); print("ko", v["key"], r["steps_ko"])


def read(keys: list[str]):
    for v in VIDEOS:
        if keys and v["key"] not in keys:
            continue
        out = RUN / v["key"]
        if (out / "recipe.json").exists():
            print("skip", v["key"]); continue
        video = pathlib.Path(CFG["video_root"]) / v["path"]
        n = int(duration(video))
        work = out / "work"; work.mkdir(parents=True, exist_ok=True)
        ts = frames(video, work / "frames")
        names = sheets(work / "frames", ts, work)
        where = ", ".join(str((work / x).resolve()) for x in names) if BACKEND == "claude" else ", ".join(names)
        if BACKEND == "codex":
            head = (f"The {len(ts)} frames are in the {len(names)} attached images, in order. Each image is a grid of "
                    f"{PER_SHEET} frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds "
                    f"written in yellow at its top-left corner. Look at every attached image.\n\n")
        else:
            head = (f"The {len(ts)} frames are in the image files {where}{'' if BACKEND == 'claude' else ' in the current folder'}. Each file is a grid of "
                f"{PER_SHEET} frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds "
                f"written in yellow at its top-left corner. Open and look at every one of these image files.\n\n")
        prompt = LEAN + "\n\n" + head + READ.replace("{N}", str(len(ts))).replace("{TIMESTAMPS}", ", ".join(map(str, ts)))
        calls = []
        lab, rec = ask(work, prompt, "read", [work / x for x in names]); calls.append(rec)
        rows = [r for r in (lab or {}).get("seconds", []) if isinstance(r, dict) and "t" in r]
        if len(rows) < len(ts) * 0.8:      # one retry when many rows are missing
            lab, rec = ask(work, prompt, "read_retry", [work / x for x in names]); calls.append(rec)
            rows = [r for r in (lab or {}).get("seconds", []) if isinstance(r, dict) and "t" in r] or rows
        rows = sorted(rows, key=lambda r: int(r["t"]))
        (out / "labels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        text = log_text(rows, n)
        if not rows:   # no reading: do not ask for steps (the grouping model invents them from an empty log)
            res = dict(key=v["key"], dish=v["dish"], n=n, frames=len(ts), rows=0, log_lines=0, steps=[], steps_ko=[], calls=calls)
            (out / "recipe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            print(v["key"], "판독 없음, 단계 묶기 생략", flush=True); continue
        steps, rec = ask(work, LEAN + "\n\n" + RECIPE.replace("{LOG}", text).replace("{N}", str(n)), "recipe"); calls.append(rec)
        st = (steps or {}).get("steps", [])
        ko, rec = korean(work, v["dish"], st); calls.append(rec)
        res = dict(key=v["key"], dish=v["dish"], n=n, frames=len(ts), rows=len(rows), log_lines=text.count("\n") + 1,
                   steps=st, steps_ko=ko, calls=calls)
        (out / "recipe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(v["key"], f"n={n} 프레임 {len(ts)} 판독 {len(rows)} 단계 {len(res['steps'])} 호출 {len(calls)}", flush=True)


def regroup(src: pathlib.Path):
    """-493: the same reading (labels.json from src/<key>/), grouped again with RECIPE and named again in Korean"""
    for v in VIDEOS:
        s = src / v["key"] / "labels.json"
        out = RUN / v["key"]
        if not s.exists() or (out / "recipe.json").exists():
            print("skip", v["key"]); continue
        rows = json.loads(s.read_text(encoding="utf-8"))
        old = json.loads((src / v["key"] / "recipe.json").read_text(encoding="utf-8"))
        work = out / "work"; work.mkdir(parents=True, exist_ok=True)
        (out / "labels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        n = old["n"]; text = log_text(rows, n); calls = []
        st = []
        if rows:
            steps, rec = ask(work, LEAN + "\n\n" + RECIPE.replace("{LOG}", text).replace("{N}", str(n)), "recipe"); calls.append(rec)
            st = (steps or {}).get("steps", [])
        ko, rec = korean(work, v["dish"], st) if st else ([], None)
        if rec: calls.append(rec)
        res = dict(key=v["key"], dish=v["dish"], n=n, frames=old["frames"], rows=len(rows), log_lines=text.count("\n") + 1 if rows else 0,
                   steps=st, steps_ko=ko, calls=calls, regrouped_from=str(src.relative_to(HERE)), recipe=RECIPE_ID)
        (out / "recipe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(v["key"], f"재묶기 단계 {len(st)} 호출 {len(calls)}", flush=True)


def apply():
    app = REPO / "apps" / "cooking_app"
    p = subprocess.run(["npx", "tsx", str(HERE / "apply.ts"), str(RUN)], cwd=app, capture_output=True, text=True, encoding="utf-8", shell=True)
    print(p.stdout[-4000:], p.stderr[-2000:])


if __name__ == "__main__":
    {"read": lambda: read(sys.argv[2:]), "ko": fill_korean, "apply": apply, "regroup": lambda: regroup(HERE / sys.argv[2])}[sys.argv[1]]()
