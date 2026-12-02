"""S15P31E109-345 v4-pack4: v4와 같은 초 단위 행위 라벨을, 4초를 2x2 격자 한 장(칸 320px, 640x360 안팎)에 담아 받는다.

s3_real r1에서 낱장 판독은 앞뒤 맥락이 없어 크게 흔들렸다. 모든 초를 읽어 연속성은 지키되, 칸을 줄여 이미지 수와 토큰을
줄이는 방향이다(팀 image_packing 실험: 640x352 한 장 약 987토큰). 호출당 격자 9장 = 36초.
정의·동사 목록·인계 방식은 v4(run_v4.py)와 같고, 프롬프트는 "격자" 두 줄만 다르다(prompt_action_v4_pack4.txt).
실행: python run_v4_pack.py --run v4p-a [--only …] [--selection smoke_selection.json --max-seconds 72]
"""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

from run import AI100, CFG, HERE, STOP, Chat, extract, now
from run_v4 import VERBS, handoff, norm, segments

PROMPT = (HERE / "prompt_action_v4_pack4.txt").read_text(encoding="utf-8")
PACK = {"grid": 2, "tile_width_px": 320, "grids_per_call": 9, "context_seconds": 6, "retries": 1}
FONT = ImageFont.truetype("arialbd.ttf", 22)


def grid(frames: list[pathlib.Path], ts: list[float], out: pathlib.Path) -> pathlib.Path:
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    tiles = []
    for f, t in zip(frames, ts):
        im = Image.open(f).convert("RGB")
        im = im.resize((PACK["tile_width_px"], round(im.height * PACK["tile_width_px"] / im.width)))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 62, 26], fill=(0, 0, 0))
        d.text((4, 1), f"{int(t)}s", fill=(255, 255, 0), font=FONT)
        tiles.append(im)
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 2, h * 2), (40, 40, 40))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % 2) * w, (i // 2) * h))
    sheet.save(out, quality=85)
    return out


def label(clip: dict, out: pathlib.Path) -> tuple[list, list]:
    key = clip["clip_sha256"][:12]
    ts = [float(t) for t in range(int(clip["duration_s"]))]
    frames = extract(AI100 / clip["video"], ts, HERE / "cache_frames_1fps" / key)
    grids = [grid(frames[k:k + 4], ts[k:k + 4], HERE / "cache_grids4" / key / f"{k:05d}.jpg") for k in range(0, len(ts), 4)]
    per_call = 4 * PACK["grids_per_call"]
    rows, receipts = [], []
    for i in range(0, len(ts), per_call):
        part, imgs = ts[i:i + per_call], grids[i // 4:(i + per_call) // 4 + (1 if (i + per_call) % 4 else 0)]
        stamps = json.dumps([int(t) for t in part])
        base = (handoff(rows) if rows else "") + PROMPT.replace("{TIMESTAMPS}", stamps)
        prompt = base
        for attempt in range(1 + PACK["retries"]):
            value, rec = Chat(out / f"call{i // per_call:03d}_try{attempt}").ask(prompt, imgs)
            receipts.append(rec)
            got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
            bad = sorted({r.get("verb") for r in got if r.get("verb") not in VERBS} - {None})
            if [float(r.get("t", -1)) for r in got] == part and not bad:
                rows += [{"t": r["t"], "verb": r["verb"], "object": norm(r.get("object")), "desc": r.get("desc")} for r in got]
                break
            prompt = base + (f"\n\nYour previous answer used verbs that are not in VERBS: {bad}. Use only words from VERBS."
                             if bad else "\n\nYour previous answer did not match the timestamps. Return exactly these timestamps.")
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
    out.mkdir(parents=True, exist_ok=True)
    rows, rec = label(clip, out)
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in rec)
    s = {"clip": clip["clip_sha256"][:12], "duration_s": clip["duration_s"], "seconds": len(rows),
         "failed_seconds": sum(1 for r in rows if r.get("failed")), "calls": len(rec),
         "input_tokens": tok("input_tokens"), "cached_input_tokens": tok("cached_input_tokens"),
         "output_tokens": tok("output_tokens"), "model_wait_s": round(sum(r["elapsed_s"] for r in rec), 1),
         "stopped_for_quota_or_auth": STOP.is_set()}
    (out / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--only")
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--max-seconds", type=float)
    a = ap.parse_args()
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    if a.only:
        clips = [c for c in clips if c["clip_sha256"][:12] in set(a.only.split(","))]
    if a.max_seconds:
        clips = [{**c, "duration_s": min(c["duration_s"], a.max_seconds)} for c in clips]
    run_dir = HERE / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=False)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (run_dir / "config.json").write_text(json.dumps({**CFG, **PACK, "run": a.run, "version": "v4-pack4", "started_at": now(),
        "prompt_sha256": sha(HERE / "prompt_action_v4_pack4.txt"), "run_v4_pack_py_sha256": sha(pathlib.Path(__file__)),
        "selection": a.selection, "max_seconds": a.max_seconds, "clips": [c["clip_sha256"] for c in clips]},
        ensure_ascii=False, indent=1), encoding="utf-8")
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
