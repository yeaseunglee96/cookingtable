"""Q3 내용 확인: 다른 계열 모델(Luna, Codex gpt-6-luna)이 앱 단계 이름과 그 구간 장면이 맞는지 본다. 정확도 아님(모델 사이 일치 확인).

python judge_luna.py <run_dir> <clip.mp4>
  run_dir/app_outcome.json 의 steps(앱이 보여 줄 단계)를 읽어, 단계마다 시작+1초·가운데·끝-1초 장면(480px, 시각 표시)을 붙여 한 번 묻는다.
  결과: run_dir/luna_judge.json (원문, 판정, 사용량, 시간)
호출 방식은 -470/-493 run.py ask_codex와 같다(codex exec, 도구 전부 끔, 이미지 -i 첨부, 사용자 설정 무시).
"""
import json, os, pathlib, subprocess, sys, time
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
CODEX = pathlib.Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai/codex/bin/codex.js"
MODEL = os.environ.get("JUDGE_MODEL", "gpt-6-luna")
LEAN = HERE / "judge_lean.txt"
DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
           "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
           "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
FONT = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 26)
EMPTY = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "s15_youtube_e2e_codex_cwd"


def grab(video, t, out):
    video = pathlib.Path(video)
    if not video.exists() and os.environ.get("FRAMES_DIR"):
        # clip already deleted (video cleanup rule): use the nearest kept 3 s frame (pod input, 640 px) and label its real second
        t = int(round(t / 3) * 3)
        src = pathlib.Path(os.environ["FRAMES_DIR"]) / video.stem / f"{t:05d}.jpg"
        while not src.exists() and t > 0:
            t -= 3; src = pathlib.Path(os.environ["FRAMES_DIR"]) / video.stem / f"{t:05d}.jpg"
        im = Image.open(src).convert("RGB"); im = im.resize((480, round(480 * im.height / im.width)))
    else:
        raw = out.with_suffix(".png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-i", str(video), "-frames:v", "1", "-vf", "scale=480:-2", str(raw)], check=True)
        im = Image.open(raw).convert("RGB"); raw.unlink()
    d = ImageDraw.Draw(im); d.rectangle((0, 0, 110, 34), fill=(0, 0, 0)); d.text((6, 27), f"{t}s", font=FONT, fill=(255, 255, 0), anchor="ls")
    im.save(out, quality=85)


def main(run_dir, video):
    run_dir, video = pathlib.Path(run_dir), pathlib.Path(video)
    o = json.loads((run_dir / "app_outcome.json").read_text(encoding="utf-8"))["outcome"]
    if o.get("kind") != "steps":
        (run_dir / "luna_judge.json").write_text(json.dumps({"skipped": o.get("kind")}, ensure_ascii=False), encoding="utf-8"); return
    jd = run_dir / "judge_frames"; jd.mkdir(exist_ok=True)
    steps, frames, imgs = [], [], []
    for i, s in enumerate(o["steps"]):
        a, b = int(s["start"]), int(s["end"])
        ts = sorted({min(b - 1, a + 1), (a + b) // 2, max(a, b - 1)})
        steps.append(f"{i + 1}. {a}-{b} | {s['label']}")
        frames.append(f"step {i + 1}: " + ", ".join(f"{t}s" for t in ts))
        for t in ts:
            f = jd / f"s{i + 1:02d}_{t:05d}.jpg"
            if not f.exists(): grab(video, t, f)
            imgs.append(f)
    prompt = (HERE / "judge_prompt.txt").read_text(encoding="utf-8").replace("{STEPS}", "\n".join(steps)).replace("{FRAMES}", "\n".join(frames))
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", MODEL, "--json",
            "-c", f"model_instructions_file={LEAN}"]
    for f in DISABLE: args += ["--disable", f]
    args += ["-i", ",".join(str(p) for p in imgs)]
    EMPTY.mkdir(exist_ok=True)
    t0 = time.time()
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=EMPTY)
    ev = []
    for line in r.stdout.splitlines():
        try: ev.append(json.loads(line))
        except json.JSONDecodeError: pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    u = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None) or {}
    ans = None
    if msgs:
        txt = msgs[-1]; i = txt.find("{")
        try: ans = json.JSONDecoder().raw_decode(txt[i:])[0] if i >= 0 else None
        except ValueError: ans = None
    out = dict(model_requested=MODEL, model_actual=None, model_actual_missing_reason="codex exec 이벤트에 실제 모델 식별이 없음",
               exit=r.returncode, wall_s=round(time.time() - t0, 1), images=len(imgs), usage=u, steps=steps, answer=ans,
               raw=msgs[-1] if msgs else None, stderr_tail=r.stderr[-500:] if not msgs else "")
    (run_dir / "luna_judge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    v = [s.get("verdict") for s in (ans or {}).get("steps", [])]
    print(run_dir.name, {k: v.count(k) for k in ("match", "partial", "wrong", "unclear")}, "missed", len((ans or {}).get("missed", [])), out["wall_s"], "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
