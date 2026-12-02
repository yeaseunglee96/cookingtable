"""S15P31E109-399 대조군: 정답(labels.ai.csv)을 만든 판독 방식을 그대로 따라 Luna로 읽는다.

따라 하는 것(`tools/labeling_handoff/checkpoints/20261022_sources100_final_v2/consumer.py` process, run.py frames):
- 30초 창, 창마다 앞뒤 2초 맥락 프레임, 1fps, 프레임 최대 1280x720, 프레임 왼쪽 위에 시각 글자
- 프레임 2장을 2560x760 한 장에 붙인 묶음 이미지(위 40px에 'Media timestamp' 글자)
- 지시문 v5(`tempura-agy-20261021-v5-parallel`) 원문과 segment → describe → audit 3단계(앞 단계 결과를 다음 단계에 붙임)
다른 것: 모델(Gemini → Luna), 이미지를 도구로 읽지 않고 첨부, 프레임은 ffmpeg 1fps 추출본(cache/<clip>/720p), 앞 120초만.
실행: python replica.py <clip12> ... [--run dev_C] [--workers 8]   (영상 env: ek100 venv의 Pillow 필요)
"""
import argparse
import concurrent.futures as cf
import json
import math
import pathlib

from PIL import Image, ImageDraw

from read_luna import codex_call
from coverage import CAP_S

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / "data/ai_training_100_20261021"
import sys  # noqa: E402
sys.path.insert(0, str(ROOT / "tools/labeling_desktop"))
from policy import PROMPT_POLICY  # noqa: E402

PHASES = [("segment", "Propose chronological observed cooking stages and short events."),
          ("describe", "Separately caption the proposed event intervals from visible evidence. Correct unsupported claims and preserve short additions/condition changes."),
          ("audit", "Recheck the descriptions and boundaries against the images. Return corrected observed segments and uncertainties; never invent plausible but unseen actions.")]


def common(start, end, offset, sheet_names):
    # consumer.py process() 의 common 문자열 원문
    return (f"Use only the explicitly listed local JPEG sheets as visual evidence. Read EVERY image with image-capable tools in chronological order. "
            f"If any image cannot be read, return {{\"error\":\"image input unavailable\"}}; do not guess. Do not read .env, credentials, other conversations or unrelated repository files. "
            f"Do not use API-key HTTP calls, shell model clients, external network tools, or write/edit files. Your final answer is JSON only, no markdown. "
            f"Images contain 1FPS frames with timestamps, up to 1280x720 per frame, two frames per sheet. Media original-source offset is {offset}s; "
            f"OUTPUT times are MEDIA-relative, not original-source time. Core [{start},{end}) with 2s preceding/following context. Cover core contiguously with no gap/overlap. "
            f"Do not claim subsecond INTERNAL boundary precision at 1FPS. The final media duration may be fractional. "
            f"Output schema: {{\"segments\":[{{\"start_s\":number,\"end_s\":number,\"label\":\"English cooking stage/event\",\"description\":\"visible objects/materials/tools/state, movements, simultaneous actions and uncertainty\"}}],\"flags\":[\"limitations\"]}}. "
            f"These are unreviewed AI drafts. Do not invent masked/missing events, hidden ingredients or heat settings. Camera cuts are not cooking events. "
            f"Window edges are computational edges requiring human review.\n{PROMPT_POLICY}\nImages to read:\n" + "\n".join(sheet_names))


def sheets(clip, start, end, n, out, offset):
    """run.py frames(): [floor(start)-2, ceil(end)+2) 초, 시각 글자 / consumer.py prompt_images(): 2장씩 2560x760."""
    secs = list(range(max(0, math.floor(start) - 2), min(n, math.ceil(end) + 2)))
    paths = []
    for i in range(0, len(secs), 2):
        canvas = Image.new("RGB", (2560, 760), "black")
        draw = ImageDraw.Draw(canvas)
        for j, sec in enumerate(secs[i:i + 2]):
            img = Image.open(HERE / "cache" / clip / "720p" / "frames" / f"{sec:04d}.jpg").convert("RGB")
            img.thumbnail((1280, 720))
            d = ImageDraw.Draw(img)
            d.rectangle((0, 0, min(img.width, 420), 34), fill="black")
            d.text((5, 3), f"t={sec:.3f}s | original={sec + offset:.3f}s", fill="white")
            canvas.paste(img, (j * 1280, 40))
            draw.text((j * 1280 + 8, 4), f"Media timestamp {sec:.3f}s", fill="white")
        p = out / f"frames-{i // 2:02d}.jpg"
        canvas.save(p, quality=90)
        paths.append(p)
    return paths


def window(run, clip, offset, n, index):
    start, end = index * 30, min(index * 30 + 30, n)
    job = HERE / "runs" / run / clip / "replica_v5" / f"win_{index:02d}"
    acc = job / "accepted.json"
    if acc.exists():
        return json.loads(acc.read_text(encoding="utf-8"))
    job.mkdir(parents=True, exist_ok=True)
    paths = sheets(clip, start, end, n, job, offset)
    base = common(start, end, offset, [p.name for p in paths])
    previous, recs = None, []
    for phase, instruction in PHASES:
        text = base + f"\nPhase {phase}: {instruction}"
        if previous is not None:
            text += f"\nPrevious proposal (NOT ground truth): {json.dumps(previous, ensure_ascii=False)}"
        rec = codex_call(job / phase, text, paths)
        (job / phase / "receipt.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        recs.append(rec)
        p = job / phase / "parsed.json"
        if not rec.get("ok") or not p.exists():
            return dict(window=index, core=[start, end], ok=False, phase_failed=phase, receipts=recs)
        previous = json.loads(p.read_text(encoding="utf-8"))
    res = dict(window=index, core=[start, end], ok=True, segments=previous["segments"], receipts=recs)
    acc.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def run_clip(run, clip, workers):
    man = {c["clip_sha256"][:12]: c for c in json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))["clips"]}
    n = len(list((HERE / "cache" / clip / "720p" / "frames").glob("*.jpg")))
    n = min(n, CAP_S)
    offset = man[clip]["original_time_offset_s"]
    with cf.ThreadPoolExecutor(workers) as ex:  # 창끼리는 독립(정답 생성도 창마다 따로)
        wins = list(ex.map(lambda i: window(run, clip, offset, n, i), range(math.ceil(n / 30))))
    out = HERE / "runs" / run / clip / "replica_v5"
    segs = [s for w in wins if w.get("ok") for s in w["segments"]]
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for w in wins for r in w["receipts"])
    summary = dict(clip=clip, res=720, batch="win30+2ctx", selection="replica_v5", frames=n, calls=sum(len(w["receipts"]) for w in wins),
                   ok_calls=sum(r.get("ok", False) for w in wins for r in w["receipts"]), windows_ok=sum(w.get("ok", False) for w in wins),
                   windows=len(wins), input_tokens=tok("input_tokens"), cached_input_tokens=tok("cached_input_tokens"),
                   output_tokens=tok("output_tokens"), reasoning_output_tokens=tok("reasoning_output_tokens"),
                   elapsed_s=round(sum(r.get("elapsed_s", 0) for w in wins for r in w["receipts"]), 1),
                   requested_model="gpt-6-luna", reasoning_effort="medium", quota_stop=any(r.get("quota_or_auth_error") for w in wins for r in w["receipts"]))
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "receipt.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="+")
    ap.add_argument("--run", default="dev_C")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    with cf.ThreadPoolExecutor(3) as ex:
        for s in ex.map(lambda c: run_clip(a.run, c, a.workers), a.clips):
            print(f"VIDEO_DONE {s['clip']} windows_ok={s['windows_ok']}/{s['windows']} ok_calls={s['ok_calls']}/{s['calls']}", flush=True)
            if s["quota_stop"]:
                print("STOP: quota/auth", flush=True)
                break


if __name__ == "__main__":
    main()
