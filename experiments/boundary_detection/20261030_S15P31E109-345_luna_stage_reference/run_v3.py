"""S15P31E109-345 v3: 영상 전체를 먼저 훑어 단계 목록을 한 번에 정하고, 그 경계만 9장으로 확인하는 2단계 방식.

1단계(훑기): 1fps 프레임을 4x4 격자 이미지로 묶어(칸마다 초 표시) 영상 전체를 한 호출에 보여 주고 단계 목록을 받는다.
            TEMPURA(arXiv 2505.01583)의 "프레임을 격자 합성 이미지로 묶어 구간을 먼저 나누는" 방식을 따랐다.
2단계(확인): 1단계 경계마다 앞뒤 4초(1fps 9장)를 새 대화에서 보여 주고 진짜 바뀌는지와 바뀌는 초를 받는다.
            경계끼리 문맥을 넘기지 않으므로 동시에 돌린다.
최종 경계 = 2단계에서 real인 경계를 change_at으로 옮긴 것. real이 아니면 그 경계를 지우고 앞 단계에 붙인다.
v1·v2(run.py)의 Codex 호출(Chat)·프레임 추출·영수증 형식을 그대로 쓴다.
실행: python run_v3.py --run v3-a [--only <clip 앞 12자리,…>] [--selection smoke_selection.json --max-seconds 60]
"""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

from run import AI100, CFG, HERE, STOP, Chat, extract, now

OVERVIEW = (HERE / "prompt_stage_v3_overview.txt").read_text(encoding="utf-8")
REFINE = (HERE / "prompt_stage_v3_refine.txt").read_text(encoding="utf-8")
V3 = {"grid_cols": 4, "grid_rows": 4, "tile_width_px": 320, "refine_half_window_s": 4, "refine_workers": 12, "retries": 1}
FONT = ImageFont.truetype("arialbd.ttf", 26)


def contact_sheets(frames: list[pathlib.Path], ts: list[float], out: pathlib.Path) -> list[pathlib.Path]:
    """16장씩 4x4로 묶고 칸 왼쪽 위에 초를 적는다."""
    out.mkdir(parents=True, exist_ok=True)
    per, sheets = V3["grid_cols"] * V3["grid_rows"], []
    for k in range(0, len(frames), per):
        tiles = []
        for f, t in zip(frames[k:k + per], ts[k:k + per]):
            im = Image.open(f).convert("RGB")
            im = im.resize((V3["tile_width_px"], round(im.height * V3["tile_width_px"] / im.width)))
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, 74, 32], fill=(0, 0, 0))
            d.text((4, 2), f"{int(t)}s", fill=(255, 255, 0), font=FONT)
            tiles.append(im)
        w, h = tiles[0].size
        sheet = Image.new("RGB", (w * V3["grid_cols"], h * V3["grid_rows"]), (40, 40, 40))
        for i, im in enumerate(tiles):
            sheet.paste(im, ((i % V3["grid_cols"]) * w, (i // V3["grid_cols"]) * h))
        p = out / f"sheet{k // per:03d}.jpg"
        sheet.save(p, quality=85)
        sheets.append(p)
    return sheets


def valid_steps(value, duration: float) -> list | None:
    steps = (value or {}).get("steps") if isinstance(value, dict) else None
    if not steps or not all(isinstance(s.get("start_s"), (int, float)) and (s.get("step") or "").strip() for s in steps):
        return None
    starts = [float(s["start_s"]) for s in steps]
    if starts[0] != 0 or starts != sorted(starts) or len(set(starts)) != len(starts) or starts[-1] >= duration:
        return None
    return [{"start_s": float(s["start_s"]), "step": s["step"].strip()} for s in steps]


def overview(clip: dict, out: pathlib.Path) -> tuple[list, list, list]:
    video = AI100 / clip["video"]
    ts = [float(t) for t in range(int(clip["duration_s"]))]
    frames = extract(video, ts, out / "frames_1fps")
    sheets = contact_sheets(frames, ts, out / "sheets")
    prompt = OVERVIEW.replace("{DURATION}", f"{clip['duration_s']:g}")
    receipts = []
    for attempt in range(1 + V3["retries"]):
        value, rec = Chat(out / f"stage1_try{attempt}").ask(prompt, sheets)  # 재시도도 새 대화(앞 답에 끌려가지 않게)
        receipts.append(rec)
        steps = valid_steps(value, clip["duration_s"])
        if steps:
            break
    else:
        steps = None
    (out / "stage1_steps.json").write_text(json.dumps(steps, ensure_ascii=False, indent=1), encoding="utf-8")
    return steps or [], frames, receipts


def refine_one(clip: dict, steps: list, i: int, out: pathlib.Path) -> tuple[dict, list]:
    """steps[i]의 시작(경계 하나)을 확인한다."""
    t, last = int(steps[i]["start_s"]), int(clip["duration_s"]) - 1
    lo = min(max(t - V3["refine_half_window_s"], 0), max(last - 8, 0))
    window = list(range(lo, min(lo + 9, last + 1)))
    frames = [out / "frames_1fps" / f"{float(s):08.2f}.jpg" for s in window]
    listing = "\n".join(f"{int(s['start_s'])}s: {s['step']}" for s in steps)
    prompt = (REFINE.replace("{STEPS}", listing).replace("{T}", str(t)).replace("{BEFORE}", steps[i - 1]["step"])
              .replace("{AFTER}", steps[i]["step"]).replace("{TIMESTAMPS}", json.dumps(window)))
    receipts, result = [], {"t": t, "before": steps[i - 1]["step"], "after": steps[i]["step"], "window": window, "missing": True}
    for attempt in range(1 + V3["retries"]):
        value, rec = Chat(out / "stage2" / f"b{i:03d}_try{attempt}").ask(prompt, frames)
        receipts.append(rec)
        if isinstance(value, dict) and isinstance(value.get("real"), bool) and (
                not value["real"] or value.get("change_at") in window):
            result = {**result, "missing": False, "real": value["real"], "change_at": value.get("change_at"),
                      "observe": value.get("observe")}
            break
    return result, receipts


def final_segments(steps: list, checks: list, duration: float) -> list[tuple[float, float, str]]:
    """real 경계만 change_at으로 옮겨 남긴다. 확인 실패(missing)는 1단계 위치 그대로 남긴다(기록에 표시)."""
    starts = [(0.0, steps[0]["step"])] if steps else []
    for c in sorted(checks, key=lambda c: c["t"]):
        if c["missing"]:
            starts.append((float(c["t"]), c["after"]))
        elif c["real"]:
            starts.append((float(c["change_at"]), c["after"]))
    merged = []
    for s, name in sorted(starts):
        if merged and s <= merged[-1][0]:  # 옮긴 결과가 앞 경계와 겹치면 하나만 남긴다
            continue
        merged.append((s, name))
    return [(s, merged[k + 1][0] if k + 1 < len(merged) else round(duration, 3), name) for k, (s, name) in enumerate(merged)]


def write_segments(path: pathlib.Path, segs: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["start_s", "end_s", "label"])
        w.writerows(segs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--only")
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--max-seconds", type=float, help="형식 시험용: 앞부분만 라벨")
    a = ap.parse_args()
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    if a.only:
        clips = [c for c in clips if c["clip_sha256"][:12] in set(a.only.split(","))]
    if a.max_seconds:
        clips = [{**c, "duration_s": min(c["duration_s"], a.max_seconds)} for c in clips]
    run_dir = HERE / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=False)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (run_dir / "config.json").write_text(json.dumps({**CFG, **V3, "run": a.run, "version": "v3", "started_at": now(),
        "prompt_overview_sha256": sha(HERE / "prompt_stage_v3_overview.txt"),
        "prompt_refine_sha256": sha(HERE / "prompt_stage_v3_refine.txt"), "run_v3_py_sha256": sha(pathlib.Path(__file__)),
        "run_py_sha256": sha(HERE / "run.py"), "selection": a.selection, "selection_sha256": sha(HERE / a.selection),
        "max_seconds": a.max_seconds, "clips": [c["clip_sha256"] for c in clips]}, ensure_ascii=False, indent=1), encoding="utf-8")

    outs = {c["clip_sha256"]: run_dir / c["clip_sha256"][:12] for c in clips}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clips)) as pool:
        stage1 = dict(zip(outs, pool.map(lambda c: overview(c, outs[c["clip_sha256"]]), clips)))
    jobs = [(c, i) for c in clips for i in range(1, len(stage1[c["clip_sha256"]][0]))]
    with concurrent.futures.ThreadPoolExecutor(max_workers=V3["refine_workers"]) as pool:
        done = list(pool.map(lambda job: refine_one(job[0], stage1[job[0]["clip_sha256"]][0], job[1],
                                                    outs[job[0]["clip_sha256"]]), jobs))

    summaries = []
    for c in clips:
        key, out = c["clip_sha256"], outs[c["clip_sha256"]]
        steps, _, rec1 = stage1[key]
        mine = [d for (cc, _), d in zip(jobs, done) if cc["clip_sha256"] == key]
        checks, rec2 = [d[0] for d in mine], [r for d in mine for r in d[1]]
        (out / "stage2_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=1), encoding="utf-8")
        s1 = [(s["start_s"], steps[k + 1]["start_s"] if k + 1 < len(steps) else round(c["duration_s"], 3), s["step"])
              for k, s in enumerate(steps)]
        write_segments(out / "segments_stage1.csv", s1)
        segs = final_segments(steps, checks, c["duration_s"])
        write_segments(out / "segments.csv", segs)
        rec = rec1 + rec2
        tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in rec)
        s = {"clip": key[:12], "duration_s": c["duration_s"], "stage1_ok": bool(steps), "stage1_calls": len(rec1),
             "stage1_boundaries": max(len(steps) - 1, 0), "stage2_calls": len(rec2),
             "stage2_real": sum(1 for x in checks if x.get("real") is True),
             "stage2_not_real": sum(1 for x in checks if x.get("real") is False),
             "stage2_missing": sum(1 for x in checks if x["missing"]),
             "moved": sum(1 for x in checks if x.get("real") and x["change_at"] != x["t"]),
             "final_boundaries": len(segs) - 1, "boundaries_per_min": round((len(segs) - 1) / (c["duration_s"] / 60), 2),
             "input_tokens": tok("input_tokens"), "cached_input_tokens": tok("cached_input_tokens"),
             "output_tokens": tok("output_tokens"), "model_wait_s": round(sum(r["elapsed_s"] for r in rec), 1),
             "stopped_for_quota_or_auth": STOP.is_set()}
        (out / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        summaries.append(s)
        print(json.dumps(s, ensure_ascii=False), flush=True)
    (run_dir / "summary.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=1), encoding="utf-8")
    print("할당량·인증 오류로 정지" if STOP.is_set() else "끝")


if __name__ == "__main__":
    main()
