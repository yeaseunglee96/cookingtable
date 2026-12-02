"""S15P31E109-345 v4: 초마다 "지금 어떤 행위인가"(고정 동사 + 대상 + 자유 서술)를 받는 행위 타임라인.

사람식 "단계" 해석을 넣지 않는다(2026-10-30 사용자 지시: 정답에 사람 기준 비중 금지). 눈에 보이는 행위가 바뀌는 곳이
모두 경계이고, 그것을 조리 단계로 묶는 일은 S4의 몫이다. 손 구분은 하지 않고 필요하면 desc에 남긴다.
호출: 영상마다 9장씩 순서대로, 매 호출 새 대화. 앞 내용은 "지금까지 나온 대상 이름 목록 + 직전 6초 라벨" 글로만 넘긴다
(v2 실측: 새 대화 호출 평균 입력 2.3만 vs 이어진 대화 8.9만).
경계(수준별)는 evaluate_v4.py가 labels.json에서 계산한다. 여기서는 (verb, object)가 바뀌는 곳으로 segments.csv만 남긴다.
실행: python run_v4.py --run v4-a [--only …] [--roi] [--selection smoke_selection.json --max-seconds 45]
"""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import pathlib

from run import AI100, CFG, HERE, STOP, Chat, extract, now

PROMPT = (HERE / "prompt_action_v4.txt").read_text(encoding="utf-8")
VERBS = set(PROMPT.split("VERBS (use exactly these words):")[1].split("Verb notes:")[0].replace(",", " ").split())
V4 = {"batch": 9, "context_seconds": 6, "retries": 1}


def norm(s) -> str:
    return " ".join(str(s or "").lower().split())


def handoff(rows: list) -> str:
    items = sorted({norm(r.get("object")) for r in rows if norm(r.get("object"))})
    recent = "\n".join(f"{int(r['t'])}s: {r.get('verb')} {r.get('object') or ''} | {r.get('desc')}"
                       for r in rows[-V4["context_seconds"]:])
    return ("Earlier in this same video. Item names used so far: " + (", ".join(items) or "(none)") +
            "\nLabels for the last seconds:\n" + recent + "\n\n")


def segments(rows: list, duration: float) -> list[tuple[float, float, str]]:
    out = []
    for r in rows:
        key = f"{r.get('verb')}|{norm(r.get('object'))}"
        if not out or out[-1][2] != key:
            out.append([float(r["t"]), None, key])
    for k, s in enumerate(out):
        s[1] = out[k + 1][0] if k + 1 < len(out) else round(duration, 3)
    return [tuple(s) for s in out]


ROI = None  # --roi: roi_boxes.json의 작업 영역 상자로 자른 프레임을 쓴다(사후 추가, 같은 세부로 픽셀을 줄이는 시험)


def roi_frames(frames: list[pathlib.Path], key: str) -> list[pathlib.Path]:
    from PIL import Image
    box = ROI[key]["box"]
    out = []
    for f in frames:
        p = HERE / "cache_frames_roi" / key / f.name
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.open(f).crop(box).save(p, quality=90)
        out.append(p)
    return out


def label(clip: dict, out: pathlib.Path) -> tuple[list, list]:
    ts = [float(t) for t in range(int(clip["duration_s"]))]
    frames = extract(AI100 / clip["video"], ts, HERE / "cache_frames_1fps" / clip["clip_sha256"][:12])
    if ROI is not None:
        frames = roi_frames(frames, clip["clip_sha256"][:12])
    rows, receipts, B = [], [], V4["batch"]
    for i in range(0, len(ts), B):
        part, imgs = ts[i:i + B], frames[i:i + B]
        stamps = json.dumps([int(t) for t in part])
        body = PROMPT if B == 9 else PROMPT.replace("You get 9 frames,", f"You get {len(part)} frames,")
        prompt = (handoff(rows) if rows else "") + body.replace("{TIMESTAMPS}", stamps)
        for attempt in range(1 + V4["retries"]):
            value, rec = Chat(out / f"call{i // B:03d}_try{attempt}").ask(prompt, imgs)
            receipts.append(rec)
            got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
            if [float(r.get("t", -1)) for r in got] == part and all(r.get("verb") in VERBS for r in got):
                rows += [{"t": r["t"], "verb": r["verb"], "object": norm(r.get("object")), "desc": r.get("desc")} for r in got]
                break
        else:
            rows += [{"t": t, "verb": None, "object": "", "desc": None, "failed": True} for t in part]
    (out / "labels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out / "segments.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["start_s", "end_s", "label"])
        w.writerows(segments(rows, clip["duration_s"]))
    return rows, receipts


def one(clip: dict, run_dir: pathlib.Path) -> dict:
    out = run_dir / clip["clip_sha256"][:12]
    rows, rec = label(clip, out)
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in rec)
    s = {"clip": clip["clip_sha256"][:12], "duration_s": clip["duration_s"], "seconds": len(rows),
         "failed_seconds": sum(1 for r in rows if r.get("failed")), "calls": len(rec),
         "segments": len(segments(rows, clip["duration_s"])), "input_tokens": tok("input_tokens"),
         "cached_input_tokens": tok("cached_input_tokens"), "output_tokens": tok("output_tokens"),
         "model_wait_s": round(sum(r["elapsed_s"] for r in rec), 1), "stopped_for_quota_or_auth": STOP.is_set()}
    (out / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--only")
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--max-seconds", type=float)
    ap.add_argument("--roi", action="store_true", help="roi_boxes.json 작업 영역으로 자른 프레임 사용")
    # 사후 추가: Codex 호출마다 약 1.8만~2만 토큰의 고정 입력이 붙고 640px 사진은 약 390토큰이라(v4 영수증 회귀),
    # 호출당 프레임을 늘리는 것이 비용을 줄이는 주된 수단이다. 기본 9는 v4 그대로.
    ap.add_argument("--batch", type=int, default=9, help="호출당 프레임 수")
    ap.add_argument("--lean", action="store_true", help="run.LEAN: 짧은 지시문·도구 끔·저장소 밖 실행(고정 입력 줄이기)")
    # 사후 추가: 동사 정의를 고친 판독 지시문(prompt_action_v5.txt 등)을 같은 코드로 돌린다. 동사 목록은 지시문에서 읽는다.
    ap.add_argument("--prompt", default="prompt_action_v4.txt", help="판독 지시문 파일")
    a = ap.parse_args()
    global ROI, PROMPT, VERBS
    PROMPT = (HERE / a.prompt).read_text(encoding="utf-8")
    VERBS = set(PROMPT.split("VERBS (use exactly these words):")[1].split("Verb notes:")[0].replace(",", " ").split())
    V4["batch"] = a.batch
    if a.lean:
        import run as run_mod
        run_mod.LEAN = True
        V4["lean"] = True
    if a.roi:
        ROI = json.loads((HERE / "roi_boxes.json").read_text(encoding="utf-8"))
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    if a.only:
        clips = [c for c in clips if c["clip_sha256"][:12] in set(a.only.split(","))]
    if a.max_seconds:
        clips = [{**c, "duration_s": min(c["duration_s"], a.max_seconds)} for c in clips]
    run_dir = HERE / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=False)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (run_dir / "config.json").write_text(json.dumps({**CFG, **V4, "run": a.run, "version": "v4", "started_at": now(),
        "prompt": a.prompt, "prompt_sha256": sha(HERE / a.prompt), "run_v4_py_sha256": sha(pathlib.Path(__file__)),
        "run_py_sha256": sha(HERE / "run.py"), "selection": a.selection, "selection_sha256": sha(HERE / a.selection), "roi": a.roi,
        "roi_boxes_sha256": sha(HERE / "roi_boxes.json") if a.roi else None,
        "max_seconds": a.max_seconds, "clips": [c["clip_sha256"] for c in clips]}, ensure_ascii=False, indent=1), encoding="utf-8")
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clips)) as pool:
        futs = {pool.submit(one, c, run_dir): c["clip_sha256"][:12] for c in clips}
        summaries = []
        for f in concurrent.futures.as_completed(futs):
            try:
                s = f.result()
            except Exception as e:  # 한 영상 실패가 다른 영상을 멈추지 않게 원인을 남긴다
                s = {"clip": futs[f], "exception": str(e)}
            summaries.append(s)
            print(json.dumps(s, ensure_ascii=False), flush=True)
    (run_dir / "summary.json").write_text(json.dumps(sorted(summaries, key=lambda s: s["clip"]), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    print("할당량·인증 오류로 정지" if STOP.is_set() else "끝")


if __name__ == "__main__":
    main()
