"""앱 판독 경로를 이 PC에서 그대로 따라 한다 (앱 → app-service StepReader → Claude Sonnet → 앱 readsteps.ts).

python app_pipeline.py run <clip.mp4> <dish> <out_dir>
  1. 앱(웹)과 같은 장면 고르기: readEvery(n) 간격(3·6·9·12초), 0초부터, 480px 폭 JPEG 0.75   (readserve.ts, media.ts thumbs)
  2. 서버와 같은 판 만들기: 448px 폭으로 줄여 4x3 한 판, 왼쪽 위 검은 상자 + 노란 "Ns"            (StepReader.sheets)
  3. 서버와 같은 세 번 호출: read → recipe → ko, 지시문은 services/app-service/.../read/ 원본 그대로 (StepReader.steps)
  4. 앱과 같은 판정: apps/cooking_app/src/lib/readsteps.ts judgeReading 을 tsx로 그대로 실행           (judge.ts)

서버와 다른 점(기록): 서버는 Anthropic API에 판을 이미지로 첨부한다. 이 PC에는 API 키가 없어 claude CLI(-p, 같은 모델
claude-sonnet-5-5·effort medium, Read 도구만 허용)를 쓰고, 첨부 대신 판 파일 경로를 머리말 끝에 한 문장 덧붙인다.
판 JPEG 품질(서버 ImageIO 기본 0.75)과 글꼴(서버 SansSerif Bold 26 → 여기 Arial Bold 26)은 근사다.
"""
from __future__ import annotations

import json, math, os, pathlib, subprocess, sys, time
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
RES = REPO / "services/app-service/src/main/resources/read"
EVERY, MAX_FRAMES, MAX_EVERY, PER_SHEET, TILE_W, THUMB_W = 3, 160, 12, 12, 448, 480
MODEL, EFFORT = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5"), os.environ.get("CLAUDE_EFFORT", "medium")
FONT = "C:/Windows/Fonts/arialbd.ttf"
EMPTY = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "s15_youtube_e2e_claude_cwd"


def res(name: str) -> str:
    return (RES / name).read_text(encoding="utf-8")


def read_every(n: int) -> int:
    """readsteps.ts readEvery"""
    every = max(EVERY, math.ceil(n / MAX_FRAMES / EVERY) * EVERY)
    return every if every <= MAX_EVERY else 0


def duration(p: pathlib.Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True)
    return float(out.stdout.strip())


def thumbs(video: pathlib.Path, times: list[int], out: pathlib.Path) -> list[pathlib.Path]:
    """media.ts thumbs (web): seek to t, draw 480 px wide, JPEG 0.75. One ffmpeg seek per frame, like the browser."""
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for t in times:
        f = out / f"t{t:05d}.jpg"
        if not f.exists():
            raw = out / f"raw_{t:05d}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-i", str(video), "-frames:v", "1",
                            "-vf", f"scale={THUMB_W}:-2", str(raw)], check=True)
            Image.open(raw).convert("RGB").save(f, quality=75)
            raw.unlink()
        files.append(f)
    return files


def sheets(times: list[int], frames: list[pathlib.Path], out: pathlib.Path) -> list[pathlib.Path]:
    """StepReader.sheets: 448-wide tiles, 4 x 3, white ground, black box 96x34, yellow '{t}s' at (x+6, baseline y+27)"""
    font = ImageFont.truetype(FONT, 26)
    names = []
    for k in range(0, len(frames), PER_SHEET):
        tiles = []
        for f in frames[k:k + PER_SHEET]:
            src = Image.open(f).convert("RGB")
            h = max(1, round(TILE_W * src.height / src.width))
            tiles.append(src.resize((TILE_W, h), Image.BILINEAR))
        h = tiles[0].height
        sh = Image.new("RGB", (4 * TILE_W, 3 * h), "white")
        d = ImageDraw.Draw(sh)
        for i, tile in enumerate(tiles):
            x, y = (i % 4) * TILE_W, (i // 4) * h
            sh.paste(tile.resize((TILE_W, h)), (x, y))
            d.rectangle((x, y, x + 95, y + 33), fill=(0, 0, 0))
            d.text((x + 6, y + 27), f"{times[k + i]}s", font=font, fill=(255, 255, 0), anchor="ls")
        p = out / f"sheet_{k // PER_SHEET + 1:02d}.jpg"
        sh.save(p, quality=75)
        names.append(p)
    return names


def last_json(text: str):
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


def ask(prompt: str, tag: str, work: pathlib.Path, add_dir: pathlib.Path | None = None) -> tuple[dict | None, dict]:
    EMPTY.mkdir(exist_ok=True)
    args = ["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--output-format", "json", "--allowedTools", "Read"]
    if add_dir: args += ["--add-dir", str(add_dir)]
    t0 = time.time()
    p = subprocess.run(args, input=prompt, cwd=EMPTY, capture_output=True, text=True, encoding="utf-8", timeout=900, shell=True)
    rec = {"stage": tag, "exit": p.returncode, "wall_s": round(time.time() - t0, 2), "requested_model": MODEL, "effort": EFFORT}
    try:
        r = json.loads(p.stdout)
    except Exception:
        rec["error"] = f"no JSON answer; stderr: {p.stderr[-300:]}"
        (work / f"{tag}.error.txt").write_text(p.stdout[-3000:] + "\n---\n" + p.stderr[-3000:], encoding="utf-8")
        return None, rec
    u = r.get("usage") or {}
    rec.update(status="ERROR" if r.get("is_error") else "SUCCESS", model_s=round((r.get("duration_ms") or 0) / 1000, 2),
               usage={k: u.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")},
               actual_models=list((r.get("modelUsage") or {}).keys()), cost_usd_reported=r.get("total_cost_usd"))
    (work / f"{tag}.response.txt").write_text(r.get("result", ""), encoding="utf-8")
    return (last_json(r.get("result", "")) if rec["status"] == "SUCCESS" else None), rec


def log_text(rows: list[dict], n: int, every: int) -> str:
    """StepReader.logText"""
    lines, key, s, e, desc = [], None, 0, 0, ""
    for r in rows:
        t = int(r["t"])
        k = str(r.get("verb", "")) + " " + str(r.get("object", "")).lower().strip()
        if k == key and t == e:
            e = min(n, t + every); continue
        if key is not None: lines.append(f"{s}-{e} | {key} | {desc}")
        key, s, e, desc = k, t, min(n, t + every), str(r.get("desc", ""))
    if key is not None: lines.append(f"{s}-{e} | {key} | {desc}")
    return "\n".join(lines)


def run(video: pathlib.Path, dish: str, out: pathlib.Path):
    out.mkdir(parents=True, exist_ok=True); work = out / "work"; work.mkdir(exist_ok=True)
    timing, calls = {}, []
    t0 = time.time()
    n = int(math.floor(duration(video)))
    every = read_every(n)
    result = {"video": str(video.name), "dish": dish, "seconds": n, "every": every, "calls": calls, "timing_s": timing}
    if not every:
        result.update(ok=False, reason="long"); (out / "server.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"); return result
    times = [t for t in (i * every for i in range(math.ceil(n / every))) if t < n]
    frames = thumbs(video, times, work / "frames"); timing["app_frames"] = round(time.time() - t0, 2)
    t1 = time.time(); sh = sheets(times, frames, work); timing["server_sheets"] = round(time.time() - t1, 2)
    lean, read, recipe, ko = res("lean_instructions.txt").strip(), res("prompt_v4f_e3.txt"), res("prompt_recipe.txt"), res("prompt_ko.txt")
    head = (f"The {len(times)} frames are in the {len(sh)} attached images. Each image is a grid of {PER_SHEET} frames "
            f"(4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n")
    # CLI deviation: there is no attachment, so name the files (one added sentence)
    head += "The attached images are these files, in order; open and look at every one: " + ", ".join(str(p) for p in sh) + "\n\n"
    # CLI deviation 2: the server's first lean sentence forbids reading files; for the read stage only, use -470's one-sentence
    # variant (lean_instructions_claude.txt: "Open the image files named ... with the Read tool"). recipe/ko keep the server text.
    lean_read = (REPO / "experiments/frame_sampling/20261106_S15P31E109-493_v6_recipe_split/lean_instructions_claude.txt").read_text(encoding="utf-8").strip()
    prompt = lean_read + "\n\n" + head + read.replace("{N}", str(len(times))).replace("{EVERY}", str(every)).replace("{TIMESTAMPS}", ", ".join(map(str, times)))
    (work / "read.prompt.txt").write_text(prompt, encoding="utf-8")
    t1 = time.time(); lab, rec = ask(prompt, "read", work, work); calls.append(rec); timing["read_call"] = round(time.time() - t1, 2)
    rows = [r for r in (lab or {}).get("seconds", []) if isinstance(r, dict) and "t" in r]
    result.update(readings=rows, sent=len(times))
    if len(rows) < len(times) // 2:
        result.update(ok=False, reason="unread", recipe=[], ko=[])
    else:
        t1 = time.time()
        st, rec = ask(lean + "\n\n" + recipe.replace("{LOG}", log_text(rows, n, every)).replace("{N}", str(n)), "recipe", work)
        calls.append(rec); timing["recipe_call"] = round(time.time() - t1, 2)
        steps = [s for s in (st or {}).get("steps", []) if isinstance(s, dict)]
        names = []
        if steps:
            lines = "\n".join(f"{i + 1}. {s.get('step', '')}" for i, s in enumerate(steps))
            t1 = time.time()
            k, rec = ask(lean + "\n\n" + ko.replace("{DISH}", dish or "unknown").replace("{LINES}", lines), "ko", work)
            calls.append(rec); timing["ko_call"] = round(time.time() - t1, 2)
            if k and len(k.get("ko", [])) == len(steps): names = [str(x) for x in k["ko"]]
        result.update(ok=bool(steps), reason="" if steps else "empty", recipe=steps, ko=names)
    timing["server_total"] = round(time.time() - t0, 2)
    (out / "server.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    # 4. the app's own judgement
    t1 = time.time()
    import shutil
    p = subprocess.run([shutil.which("npx.cmd") or "npx", "-y", "tsx@4.20.6", str(HERE / "judge.ts"), str(out.resolve() / "server.json"),
                        str(out.resolve() / "app_outcome.json")],
                       cwd=REPO / "apps/cooking_app", capture_output=True, text=True, encoding="utf-8")
    timing["app_judge"] = round(time.time() - t1, 2)
    if p.returncode or not (out / "app_outcome.json").exists():
        (out / "judge.error.txt").write_text(p.stdout + p.stderr, encoding="utf-8")
    (out / "server.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    if sys.argv[1] == "run":
        r = run(pathlib.Path(sys.argv[2]), sys.argv[3], pathlib.Path(sys.argv[4]))
        print(json.dumps({k: r.get(k) for k in ("video", "seconds", "every", "ok", "reason", "timing_s")}, ensure_ascii=False))
