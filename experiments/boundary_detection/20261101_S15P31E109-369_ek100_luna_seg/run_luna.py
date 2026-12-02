"""S15P31E109-369: EK100 영상을 Codex gpt-6-luna 헤드리스로 1fps 판독한다(345 lean 방식 일반화).

조건(--batch 호출당 장수, --width 사진 가로 px, --prompt 지시문)을 바꿔 같은 영상에 돌리고, 영수증(토큰·시간)을 남긴다.
매 호출 새 대화. 앞 내용은 "지금까지 나온 대상 이름 + 직전 6초 라벨" 글로만 넘긴다(345 v4와 같음).
345와 다른 점(사후 아님, 실행 전 결정):
- 동사 목록 밖 답도 버리지 않고 그대로 둔다(경계 채점은 어휘와 무관). 형식(t 목록)이 틀린 경우만 1회 재시도.
- 영상 하나 안의 호출은 순서대로, 영상끼리는 동시에(--workers).
실행: python run_luna.py --run b18w640 --selection selection_dev.json --batch 18 --width 640
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import pathlib
import re
import subprocess
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/S15P31E109")  # 팀 영상 원본(LFS)이 받아져 있는 작업본
WORK = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work")  # 영상·프레임(저장소 밖, CC BY-NC)
CODEX = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
MODEL = "gpt-6-luna"
STOP = threading.Event()
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
QUOTA = re.compile(r"rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|\b401\b|\b429\b", re.I)
CONTEXT_S = 6


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


VIDEO_PATHS: dict = {}  # 선정 파일의 "paths"(저장소 루트 기준). 없으면 EK100 다운로드 폴더


def frames_1fps(video_id: str) -> list[pathlib.Path]:
    """640px 1fps 원본 프레임(한 번만 추출). 파일 이름 = 초 번호. fps 필터의 n번째 출력 = n초."""
    out = WORK / "frames_1fps_640" / video_id
    done = out / "_done.json"
    video = (REPO / VIDEO_PATHS[video_id]) if video_id in VIDEO_PATHS else WORK / "videos" / f"{video_id}.MP4"
    while not done.exists() and not video.exists():  # 이미 뽑은 프레임이 있으면 원본은 필요 없다(사용 끝난 원본은 지운다)  # 다운로드가 끝나면(md5 확인 후 이름이 바뀜) 시작한다
        time.sleep(20)
    out.mkdir(parents=True, exist_ok=True)
    lock = out / "_extracting.lock"
    while not done.exists():
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL)  # 여러 실행이 같은 영상을 동시에 뽑지 않게
        except FileExistsError:
            time.sleep(5)
            continue
        os.close(fd)
        if done.exists():
            break
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(video),
                        "-vf", "fps=1:round=near,scale=640:-2", "-q:v", "4", "-start_number", "0", "-y",
                        str(out / "%05d.jpg")], check=True)
        done.write_text(json.dumps({"frames": len(list(out.glob("*.jpg"))), "at": now()}))
        lock.unlink()
    return sorted(out.glob("*.jpg"))


def frames_at(video_id: str, width: int) -> list[pathlib.Path]:
    src = frames_1fps(video_id)
    if width == 640:
        return src
    from PIL import Image
    out = WORK / f"frames_1fps_{width}" / video_id
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for p in src:
        q = out / p.name
        if not q.exists():
            im = Image.open(p)
            im.resize((width, round(im.height * width / im.width / 2) * 2), Image.LANCZOS).save(q, quality=85)
        res.append(q)
    return res


def motion_box(video_id: str, frames: list) -> tuple:
    """1fps 프레임의 이웃 차이가 자주 큰 영역(손·도구가 움직이는 작업 영역)의 상자. 화면 비율 16:9 이상으로 넓히고 10% 여백.
    정답·모델을 보지 않는다. 결과는 WORK/roi_motion/<video>.json에 남긴다."""
    import numpy as np
    from PIL import Image
    cache = WORK / "roi_motion" / f"{video_id}.json"
    if cache.exists():
        return tuple(json.loads(cache.read_text())["box"])
    step = max(1, len(frames) // 300)
    prev, acc = None, None
    for f in frames[::step]:
        g = np.asarray(Image.open(f).convert("L"), dtype=np.int16)
        if prev is not None:
            m = (np.abs(g - prev) > 25).astype(np.float32)
            acc = m if acc is None else acc + m
        prev = g
    H, W = prev.shape
    if acc is None or acc.max() == 0:
        box = (0, 0, W, H)
    else:
        thr = np.quantile(acc[acc > 0], 0.5)
        ys, xs = np.nonzero(acc >= thr)
        x0, x1 = np.quantile(xs, [0.02, 0.98]); y0, y1 = np.quantile(ys, [0.02, 0.98])
        cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 1.2, (y1 - y0) * 1.2
        w, h = max(w, h * 16 / 9, W * 0.3), max(h, w * 9 / 16)
        w, h = min(w, W), min(h, H)
        x0, y0 = min(max(0, cx - w / 2), W - w), min(max(0, cy - h / 2), H - h)
        box = (int(x0), int(y0), int(x0 + w), int(y0 + h))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"box": box, "frame_size": [W, H], "sampled_every": step}))
    return box


def roi_frames(video_id: str, frames: list, width: int) -> list:
    from PIL import Image
    box = motion_box(video_id, frames)
    out = WORK / f"roi_motion_{width}" / video_id
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for p in frames:
        q = out / p.name
        if not q.exists():
            im = Image.open(p).crop(box)
            im.resize((width, round(im.height * width / im.width / 2) * 2), Image.LANCZOS).save(q, quality=88)
        res.append(q)
    return res


def grid_images(video_id: str, part: list, frames: list, cols: int, rows_: int, cell: int, tag: str = "") -> list[pathlib.Path]:
    """cols×rows 칸에 프레임을 읽는 순서(왼→오, 위→아래)로 붙이고 칸 왼쪽 위에 초를 적는다."""
    from PIL import Image, ImageDraw
    out = WORK / f"grid_{cols}x{rows_}_{cell}{tag}" / video_id
    out.mkdir(parents=True, exist_ok=True)
    res, per = [], cols * rows_
    for g in range(0, len(part), per):
        ts_ = part[g:g + per]
        q = out / f"{ts_[0]:05d}_{ts_[-1]:05d}.jpg"
        if not q.exists():
            ims = [Image.open(frames[t]).convert("RGB") for t in ts_]
            h = round(ims[0].height * cell / ims[0].width)
            canvas = Image.new("RGB", (cols * cell, rows_ * h), "black")
            d = ImageDraw.Draw(canvas)
            for k, (t, im) in enumerate(zip(ts_, ims)):
                x, y = (k % cols) * cell, (k // cols) * h
                canvas.paste(im.resize((cell, h), Image.LANCZOS), (x, y))
                d.rectangle([x, y, x + 34, y + 16], fill="black")
                d.text((x + 3, y + 2), f"{t}s", fill="yellow")
            canvas.save(q, quality=88)
        res.append(q)
    return res


def first_json(text: str):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    value, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
    return value


def ask(folder: pathlib.Path, prompt: str, images: list[pathlib.Path]) -> tuple[object, dict]:
    if STOP.is_set():
        raise RuntimeError("stopped for quota/auth")
    folder.mkdir(parents=True, exist_ok=True)
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"
    cwd.mkdir(exist_ok=True)
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", MODEL, "--json",
            "-c", f"model_instructions_file={HERE / 'lean_instructions.txt'}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    if images:
        args += ["-i", ",".join(str(p) for p in images)]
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


def norm(s) -> str:
    return " ".join(str(s or "").lower().split())


def handoff(rows: list) -> str:
    items = sorted({norm(r.get("object")) for r in rows if norm(r.get("object"))})
    recent = "\n".join(f"{int(r['t'])}s: {r.get('verb')} {r.get('object') or ''} | {r.get('desc')}" for r in rows[-CONTEXT_S:])
    return ("Earlier in this same video. Item names used so far: " + (", ".join(items[-60:]) or "(none)") +
            "\nLabels for the last seconds:\n" + recent + "\n\n")


def label_video(video_id: str, run_dir: pathlib.Path, cfg: dict, prompt_text: str) -> dict:
    out = run_dir / video_id
    if (out / "summary.json").exists():
        return json.loads((out / "summary.json").read_text(encoding="utf-8"))
    t_start = time.monotonic()
    frames = frames_at(video_id, cfg["width"])
    if cfg.get("roi") == "motion":  # 사후 추가: 넓은 화각에서 작업 영역만 잘라 칸·사진의 세부를 지킨다
        frames = roi_frames(video_id, frames_1fps(video_id), cfg["width"])
    t_frames = time.monotonic() - t_start
    step = cfg["every"]
    idx = list(range(0, len(frames), step))
    if cfg.get("keep"):  # S1 후보로 고른 초만 판독(사후 아님: 조건 이름에 표시)
        keep = json.loads((HERE / cfg["keep"]).read_text())[video_id]
        idx = sorted(t for t in set(keep) if 0 <= t < len(frames))
    rows, receipts, B = [], [], cfg["batch"]
    if not cfg["handoff"]:  # 사후 추가: 요약을 넘기지 않으면 호출끼리 독립이라 한 영상의 호출을 동시에 보낸다(실제 경과 시간 측정)
        def one_call(i):
            part = idx[i:i + B]
            imgs = grid_images(video_id, part, frames, *cfg["grid"]) if cfg.get("grid") else [frames[k] for k in part]
            stamps = json.dumps(part)
            body = prompt_text.replace("{N}", str(len(part))).replace("{TIMESTAMPS}", stamps)
            prompt, recs = body, []
            for attempt in range(2):
                value, rec = ask(out / f"call{i // B:04d}_try{attempt}", prompt, imgs)
                recs.append(rec)
                got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
                try:
                    ok = [int(round(float(r.get("t", -1)))) for r in got] == part
                except (TypeError, ValueError):
                    ok = False
                if ok:
                    return [{"t": int(round(float(r["t"]))), "verb": norm(r.get("verb")), "object": norm(r.get("object")),
                             "desc": r.get("desc")} for r in got], recs
                prompt = (f"Your answer did not follow the format for timestamps {stamps}. Re-answer ONLY the JSON with exactly "
                          "these timestamps, each with t, verb, object and desc.\n\n" + body)
            return [{"t": t, "verb": None, "object": "", "desc": None, "failed": True} for t in part], recs
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            for got, recs in pool.map(one_call, range(0, len(idx), B)):
                rows += got
                receipts += recs
    for i in range(0, len(idx), B) if cfg["handoff"] else []:
        part = idx[i:i + B]
        imgs = (grid_images(video_id, part, frames, *cfg["grid"], tag="_roi" if cfg.get("roi") else "") if cfg.get("grid")
                else [frames[k] for k in part])
        stamps = json.dumps(part)
        body = prompt_text.replace("{N}", str(len(part))).replace("{TIMESTAMPS}", stamps)
        prompt = (handoff(rows) if rows and cfg["handoff"] else "") + body
        for attempt in range(2):
            value, rec = ask(out / f"call{i // B:04d}_try{attempt}", prompt, imgs)
            receipts.append(rec)
            got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
            try:
                ok = [int(round(float(r.get("t", -1)))) for r in got] == part
            except (TypeError, ValueError):
                ok = False
            if ok:
                rows += [{"t": int(round(float(r["t"]))), "verb": norm(r.get("verb")), "object": norm(r.get("object")),
                          "desc": r.get("desc")} for r in got]
                break
            prompt = (f"Your answer did not follow the format for timestamps {stamps}. Re-answer ONLY the JSON with exactly "
                      "these timestamps, each with t, verb, object and desc.\n\n" + body)
        else:
            rows += [{"t": t, "verb": None, "object": "", "desc": None, "failed": True} for t in part]
    (out / "labels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in receipts)
    s = {"video": video_id, "seconds_labeled": len(rows), "frames_available": len(frames),
         "failed_seconds": sum(1 for r in rows if r.get("failed")), "calls": len(receipts),
         "input_tokens": tok("input_tokens"), "cached_input_tokens": tok("cached_input_tokens"),
         "output_tokens": tok("output_tokens"), "reasoning_output_tokens": tok("reasoning_output_tokens"),
         "model_wait_s": round(sum(r["elapsed_s"] for r in receipts), 1), "frame_prep_s": round(t_frames, 1),
         "wall_s": round(time.monotonic() - t_start, 1), "stopped_for_quota_or_auth": STOP.is_set()}
    if not STOP.is_set():
        (out / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--selection", required=True)
    ap.add_argument("--only")
    ap.add_argument("--batch", type=int, default=18)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--every", type=int, default=1, help="k초마다 한 장(1=1fps)")
    ap.add_argument("--prompt", default="prompt_v4e.txt")
    ap.add_argument("--no-handoff", action="store_true")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--roi", choices=["motion"], help="움직임이 잦은 작업 영역만 잘라 쓴다(사후 추가)")
    ap.add_argument("--runs-dir", help="실행 결과를 둘 폴더(기본 이 폴더의 runs). 다른 Task 폴더에 결과를 남길 때")
    ap.add_argument("--keep", help="영상별 판독할 초 목록 JSON(make_keep.py 출력)")
    ap.add_argument("--grid", help="COLSxROWSxCELL, 예: 3x3x320 (여러 초를 한 장에 붙임)")
    a = ap.parse_args()
    sel_path = pathlib.Path(a.selection) if pathlib.Path(a.selection).is_absolute() else HERE / a.selection
    sel_doc = json.loads(sel_path.read_text(encoding="utf-8"))
    sel = sel_doc["videos"]
    VIDEO_PATHS.update(sel_doc.get("paths", {}))
    if a.only:
        sel = [v for v in sel if v in set(a.only.split(","))]
    cfg = {"batch": a.batch, "width": a.width, "every": a.every, "prompt": a.prompt, "handoff": not a.no_handoff,
           "model": MODEL, "lean": True,
           "grid": [int(x) for x in a.grid.split("x")] if a.grid else None, "keep": a.keep, "roi": a.roi}
    run_dir = (pathlib.Path(a.runs_dir).resolve() if a.runs_dir else HERE / "runs") / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    cfg_path = run_dir / "config.json"
    record = {**cfg, "run": a.run, "selection": a.selection, "videos": sel, "prompt_sha256": sha(HERE / a.prompt),
              "run_luna_py_sha256": sha(pathlib.Path(__file__)), "lean_instructions_sha256": sha(HERE / "lean_instructions.txt")}
    if cfg_path.exists():
        old = json.loads(cfg_path.read_text(encoding="utf-8"))
        if {k: old.get(k) for k in cfg} != cfg or old.get("prompt_sha256") != record["prompt_sha256"]:
            raise SystemExit("같은 실행 ID에 다른 조건으로 이어 붙이지 않는다")
    else:
        cfg_path.write_text(json.dumps({**record, "started_at": now()}, ensure_ascii=False, indent=1), encoding="utf-8")
    t0 = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
        futs = {pool.submit(label_video, v, run_dir, cfg, (HERE / a.prompt).read_text(encoding="utf-8")): v for v in sel}
        summaries = []
        for f in concurrent.futures.as_completed(futs):
            try:
                s = f.result()
            except Exception as e:  # 한 영상 실패가 다른 영상을 멈추지 않게
                s = {"video": futs[f], "exception": repr(e)}
            summaries.append(s)
            print(json.dumps(s, ensure_ascii=False), flush=True)
    (run_dir / "summary.json").write_text(json.dumps({"elapsed_s": round(time.monotonic() - t0, 1),
        "videos": sorted(summaries, key=lambda s: s["video"])}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("할당량·인증 오류로 정지" if STOP.is_set() else "끝", flush=True)


if __name__ == "__main__":
    main()
