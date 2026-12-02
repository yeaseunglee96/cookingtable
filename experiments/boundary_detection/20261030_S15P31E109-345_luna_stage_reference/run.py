"""S15P31E109-345: Luna 1fps 단계(recipe step) 라벨 — 고정 정답 후보와 자기 일관성 측정용 실행기(--version v1|v2).

영상마다 Codex 대화 하나에서 1fps 프레임을 9장씩 이어서 보여 주고, 초마다 "새 단계 시작 여부"와 단계 이름을 받는다.
대화를 이어 갈수록 앞 이미지가 다시 입력돼 비용이 제곱으로 늘어(311 smoke-v1) 4호출마다 새 대화로 바꾸고,
지금까지의 단계 목록과 직전 9초 라벨을 글로 넘긴다.
경계 = new_step이 true인 초(0초 제외). 후처리(짧은 구간 합치기 등)는 하지 않는다(사전 등록 3절).
모델: Codex gpt-6-luna(요청 이름, 실제 런타임은 이벤트에 없으면 unknown). 할당량·인증 오류면 새 요청을 멈춘다.
실행: python run.py --run ref-a [--only <clip 앞 12자리,…>]
"""
import argparse
import concurrent.futures
import csv
import datetime
import hashlib
import json
import os
import pathlib
import re
import subprocess
import threading
import time

import imageio_ffmpeg

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
AI100 = REPO / "data/ai_training_100_20261021"
CODEX = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
CFG = {"model": "gpt-6-luna", "fps": 1, "batch": 9, "calls_per_chat": 4, "frame_width_px": 640, "retries": 1}
# v2: 매 호출을 새 대화로 열고 "앞 내용 요약 글 + 새 9장"만 넣는다(사용자 제안, 2026-10-30).
# v1 실측에서 같은 대화로 이어진 호출은 앞 사진을 다시 읽어 평균 입력 8.9만, 새 대화 첫 호출은 2.3만이었다.
VERSIONS = {"v1": {"prompt": "prompt_stage_v1.txt", "calls_per_chat": 4},
            "v2": {"prompt": "prompt_stage_v2.txt", "calls_per_chat": 1}}
PROMPT = ""
VERSION = "v1"
STOP = threading.Event()
# 사후 추가(v4 영수증 회귀): 호출마다 이미지와 상관없는 고정 입력이 약 2만 토큰 붙는다. LEAN이면 같은 사진·프롬프트로
# (1) 기본 지시문을 짧은 판독 지시문으로 바꾸고 (2) 쓰지 않는 도구 기능을 끄고 (3) 저장소 밖 빈 폴더에서 실행해
# 저장소 AGENTS.md가 지시문에 들어가지 않게 한다. 사용자 설정 파일은 바꾸지 않고 호출 인자로만 적용한다.
# 시험(노출 클립 9장 1회): 21,790 → 13,694 토큰.
LEAN = False
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")
QUOTA = re.compile(r"rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|\b401\b|\b429\b", re.I)


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def extract(video: pathlib.Path, ts: list[float], out: pathlib.Path) -> list[pathlib.Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for t in ts:
        p = out / f"{t:08.2f}.jpg"
        if not p.exists():
            subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video),
                            "-frames:v", "1", "-vf", f"scale={CFG['frame_width_px']}:-2", "-q:v", "4", "-y", str(p)],
                           check=True)
        files.append(p)
    return files


def first_json(text: str):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    value, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
    return value


class Chat:
    """Codex 헤드리스 대화 하나. 첫 호출은 exec, 이후는 exec resume <thread> 로 문맥을 이어 간다(311과 같은 방식)."""

    def __init__(self, folder: pathlib.Path):
        self.folder, self.thread, self.n = folder, None, 0
        folder.mkdir(parents=True, exist_ok=True)

    def ask(self, prompt: str, images: list[pathlib.Path]) -> tuple[object, dict]:
        if STOP.is_set():
            raise RuntimeError("stopped for quota/auth")
        self.n += 1
        base = ["node", str(CODEX), "exec"] + (["resume", self.thread] if self.thread else [])
        args = base + ["-", "--skip-git-repo-check", "--ignore-user-config", "-m", CFG["model"], "--json"]
        cwd = self.folder
        if LEAN:
            args += ["-c", f"model_instructions_file={HERE / 'lean_instructions.txt'}"]
            for f in LEAN_DISABLE:
                args += ["--disable", f]
            cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd"
            cwd.mkdir(exist_ok=True)
        if images:
            args += ["-i", ",".join(str(p) for p in images)]
        t0, began = time.monotonic(), now()
        res = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=cwd)
        tag = f"call{self.n:03d}"
        (self.folder / f"{tag}.prompt.txt").write_text(prompt, encoding="utf-8")
        (self.folder / f"{tag}.events.jsonl").write_text(res.stdout, encoding="utf-8")
        if res.stderr.strip():
            (self.folder / f"{tag}.stderr.txt").write_text(res.stderr, encoding="utf-8")
        events = []
        for line in res.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        if self.thread is None:
            self.thread = next((e.get("thread_id") for e in events if e.get("type") == "thread.started"), None)
        errs = " ".join(str(e) for e in events if e.get("type") in ("error", "turn.failed")) + " " + res.stderr
        msgs = [e["item"]["text"] for e in events if e.get("item", {}).get("type") == "agent_message"]
        # 동시 호출이 많으면 모델 목록 새로고침 429·웹소켓 403이 stderr에 찍혀도 HTTP로 다시 붙어 정상 응답한다(v4-b에서 오탐 정지).
        # 그래서 호출이 실제로 실패했을 때만 할당량·인증 오류로 보고 새 요청을 멈춘다.
        if QUOTA.search(errs) and (res.returncode != 0 or not msgs):
            STOP.set()
        usage = next((e.get("usage") for e in events if e.get("type") == "turn.completed"), None)
        receipt = {"call": self.n, "thread": self.thread, "images": len(images), "started_at": began, "finished_at": now(),
                   "elapsed_s": round(time.monotonic() - t0, 2), "returncode": res.returncode, "usage": usage,
                   "requested_model": CFG["model"], "lean": LEAN, "actual_runtime_model": None, "actual_runtime_model_missing_reason":
                   "codex exec 이벤트에 실제 모델 식별이 없음", "quota_or_auth_error": STOP.is_set()}
        value = None
        if res.returncode == 0 and msgs:
            try:
                value = first_json(msgs[-1])
            except (ValueError, json.JSONDecodeError):
                receipt["parse_error"] = True
        (self.folder / f"{tag}.receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
        return value, receipt


def segments(rows: list, duration: float) -> list[tuple[float, float, str]]:
    """new_step이 true인 초에서 구간을 시작한다. 0초는 항상 시작. 실패한 초는 앞 구간에 붙인다."""
    starts = [(0.0, rows[0].get("step") or "")] if rows else []
    for r in rows[1:]:
        if r.get("new_step") is True:
            starts.append((float(r["t"]), r.get("step") or ""))
    return [(s, starts[i + 1][0] if i + 1 < len(starts) else round(duration, 3), name) for i, (s, name) in enumerate(starts)]


def handoff(rows: list) -> str:
    segs = segments(rows, float(rows[-1]["t"]) + 1)
    steps = "\n".join(f"{s:g}-{e:g}s: {name}" for s, e, name in segs)
    recent = "\n".join(f"{int(r['t'])}s: step={r.get('step')} new_step={r.get('new_step')} | {r.get('observe')}" for r in rows[-9:])
    if VERSION == "v1":
        return ("You are continuing to segment the same cooking video. The steps you found so far are:\n" + steps +
                "\n\nYour labels for the last 9 seconds were:\n" + recent +
                "\n\nContinue from there. If the last step is still going on, keep its exact name and new_step=false.\n\n")
    # v2: v1에서 "같은 이름 유지" 지시가 한 단계를 몇 분씩 붙잡는 고착을 키운 것으로 보여(README 6절) 조건을 붙인다.
    return ("Summary of the same cooking video so far (steps you found, start-end seconds):\n" + steps +
            "\n\nWhat the last 9 seconds looked like:\n" + recent +
            "\n\nContinue with the new frames below. Keep the last step's name only if the same main cooking action on the "
            "same ingredient clearly continues; otherwise start a new step.\n\n")


def label(clip: dict, out: pathlib.Path) -> tuple[list, list]:
    video = AI100 / clip["video"]
    ts = [float(t) for t in range(int(clip["duration_s"]))]  # 0..floor(duration)-1, 모두 영상 안
    frames = extract(video, ts, out / "frames_1fps")
    chat, rows, receipts, B = Chat(out / "chat000"), [], [], CFG["batch"]
    for i in range(0, len(ts), B):
        part, imgs, call_i = ts[i:i + B], frames[i:i + B], i // B
        stamps = json.dumps([int(t) for t in part])
        if call_i and call_i % CFG["calls_per_chat"] == 0:
            chat = Chat(out / f"chat{call_i // CFG['calls_per_chat']:03d}")
            prompt = handoff(rows) + PROMPT.replace("{TIMESTAMPS}", stamps)
        elif call_i == 0:
            prompt = PROMPT.replace("{TIMESTAMPS}", stamps)
        else:
            prompt = ("Next batch of the same video. Same rules and JSON format as before. Timestamps (seconds): " + stamps +
                      ". Return ONLY the JSON object for these timestamps.")
        for _ in range(1 + CFG["retries"]):
            value, rec = chat.ask(prompt, imgs)
            receipts.append(rec)
            got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
            ok = [float(r.get("t", -1)) for r in got] == part and all(
                isinstance(r.get("new_step"), bool) and (r.get("step") or "").strip() for r in got)
            if ok:
                rows += got
                break
            prompt = (f"Your answer did not follow the format for timestamps {stamps}. Re-answer ONLY the JSON with exactly "
                      "these timestamps, each with t, observe, new_step (boolean) and a non-empty step.")
        else:
            rows += [{"t": t, "observe": None, "new_step": None, "step": None, "failed": True} for t in part]
    (out / "labels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out / "segments.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["start_s", "end_s", "label"])
        w.writerows(segments(rows, clip["duration_s"]))
    return rows, receipts


def one(clip: dict, run_dir: pathlib.Path) -> dict:
    out = run_dir / clip["clip_sha256"][:12]
    rows, rec = label(clip, out)
    segs = segments(rows, clip["duration_s"])
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in rec)
    renamed = sum(1 for a, b in zip(rows, rows[1:]) if b.get("new_step") is False and a.get("step") and b.get("step")
                  and a["step"] != b["step"])
    summ = {"clip": clip["clip_sha256"][:12], "duration_s": clip["duration_s"], "seconds": len(rows),
            "failed_seconds": sum(1 for r in rows if r.get("failed")), "calls": len(rec),
            "retried_calls": len(rec) - -(-len(rows) // CFG["batch"]), "steps": len(segs),
            "boundaries_per_min": round((len(segs) - 1) / (clip["duration_s"] / 60), 2),
            "name_changed_without_new_step": renamed,
            "input_tokens": tok("input_tokens"), "cached_input_tokens": tok("cached_input_tokens"),
            "output_tokens": tok("output_tokens"), "model_wait_s": round(sum(r["elapsed_s"] for r in rec), 1),
            "stopped_for_quota_or_auth": STOP.is_set()}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    return summ


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--only")
    ap.add_argument("--selection", default="selection.json", help="형식 시험은 시험 영상이 아닌 smoke_selection.json")
    ap.add_argument("--max-seconds", type=float, help="형식 시험용: 앞부분만 라벨")
    ap.add_argument("--version", choices=sorted(VERSIONS), default="v1")
    a = ap.parse_args()
    global PROMPT, VERSION
    VERSION = a.version
    PROMPT = (HERE / VERSIONS[a.version]["prompt"]).read_text(encoding="utf-8")
    CFG["calls_per_chat"] = VERSIONS[a.version]["calls_per_chat"]
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    if a.max_seconds:
        clips = [{**c, "duration_s": min(c["duration_s"], a.max_seconds)} for c in clips]
    if a.only:
        keep = set(a.only.split(","))
        clips = [c for c in clips if c["clip_sha256"][:12] in keep]
    run_dir = HERE / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=False)  # 같은 실행 ID를 덮어쓰지 않는다
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (run_dir / "config.json").write_text(json.dumps({**CFG, "run": a.run, "version": a.version, "started_at": now(),
        "prompt": VERSIONS[a.version]["prompt"], "prompt_sha256": sha(HERE / VERSIONS[a.version]["prompt"]),
        "run_py_sha256": sha(pathlib.Path(__file__)),
        "selection": a.selection, "selection_sha256": sha(HERE / a.selection), "max_seconds": a.max_seconds,
        "clips": [c["clip_sha256"] for c in clips]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clips)) as pool:
        futs = {pool.submit(one, c, run_dir): c["clip_sha256"][:12] for c in clips}
        summaries = []
        for f in concurrent.futures.as_completed(futs):
            try:
                s = f.result()
            except Exception as e:  # 한 영상 실패가 다른 영상을 멈추지 않게, 원인을 남긴다.
                s = {"clip": futs[f], "exception": str(e)}
            summaries.append(s)
            print(json.dumps(s, ensure_ascii=False), flush=True)
    (run_dir / "summary.json").write_text(json.dumps(sorted(summaries, key=lambda s: s["clip"]), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    print("할당량·인증 오류로 정지" if STOP.is_set() else "끝")


if __name__ == "__main__":
    main()
