"""앱 숏폼 단계를 판독 단계로 바꾸기 전 검증 (S15P31E109-432).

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
RUN = HERE / "runs" / os.environ.get("RUN_ID", "v1")
CFG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
MODEL, EVERY, WIDTH, PER_SHEET = os.environ.get("MODEL") or CFG["model"], CFG["every_s"], CFG["width"], CFG["per_sheet"]
LEAN = (HERE / "lean_instructions.txt").read_text(encoding="utf-8").strip()
READ = (HERE / "prompt_v4f_e3.txt").read_text(encoding="utf-8")
RECIPE = (HERE / "prompt_recipe.txt").read_text(encoding="utf-8")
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


def ask(cwd: pathlib.Path, prompt: str, tag: str) -> tuple[dict | None, dict]:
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
        key = (r.get("verb") or "", str(r.get("object") or "").lower().strip())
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
    for v in CFG["videos"]:
        f = RUN / v["key"] / "recipe.json"
        if not f.exists(): continue
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("steps_ko"): continue
        r["steps_ko"], rec = korean(RUN / v["key"] / "work", v["dish"], r["steps"]); r["calls"].append(rec)
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8"); print("ko", v["key"], r["steps_ko"])


def read(keys: list[str]):
    for v in CFG["videos"]:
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
        head = (f"The {len(ts)} frames are in the image files {', '.join(names)} in the current folder. Each file is a grid of "
                f"{PER_SHEET} frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds "
                f"written in yellow at its top-left corner. Open and look at every one of these image files.\n\n")
        prompt = LEAN + "\n\n" + head + READ.replace("{N}", str(len(ts))).replace("{TIMESTAMPS}", ", ".join(map(str, ts)))
        calls = []
        lab, rec = ask(work, prompt, "read"); calls.append(rec)
        rows = [r for r in (lab or {}).get("seconds", []) if isinstance(r, dict) and "t" in r]
        if len(rows) < len(ts) * 0.8:      # one retry when many rows are missing
            lab, rec = ask(work, prompt, "read_retry"); calls.append(rec)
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


def apply():
    app = REPO / "apps" / "cooking_app"
    p = subprocess.run(["npx", "tsx", str(HERE / "apply.ts"), str(RUN)], cwd=app, capture_output=True, text=True, encoding="utf-8", shell=True)
    print(p.stdout[-4000:], p.stderr[-2000:])


if __name__ == "__main__":
    {"read": lambda: read(sys.argv[2:]), "ko": fill_korean, "apply": apply}[sys.argv[1]]()
