"""S15P31E109-375 S1→S4 경로 v1: S1 후보 주변 프레임만 Luna가 확인한다.

S1: CLIP B/16 창 3 강도에서 분당 CAND_D개 후보(2초 간격 억제).
S2(프레임 선별): 후보 t=i-0.5마다 초 i-2, i-1 | i, i+1 네 장을 가로 띠 한 장으로 붙인다(칸 320px, 가운데 빨간 선).
S3(Luna 판독): 띠 BATCH장을 한 호출로 보내고, 띠마다 바뀜 정도 0~3과 앞·뒤 "동사 대상"을 받는다.
S4(산출): 강도 = 바뀜 정도 + 대상 바뀜 가산 + S1 강도(작은 가중). 굵기 파라미터는 그대로 분당 경계 수.
실행: python verify.py --split dev --run v1 [--cand 20] [--batch 25]
출력: runs/verify_<run>/<영상>/call*/(prompt·events·receipt), answers.json
"""
import argparse
import json
import pathlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

import lab
import scorers as sc

sys.path.insert(0, str(lab.B / "20261101_S15P31E109-369_ek100_luna_seg"))
import run_luna as rl  # noqa: E402

B16 = "ViT-B-16_laion2b_s34b_b88k"
CELL = 320

PROMPT = """You see {n} image strips from first-person kitchen videos. Each strip shows 4 frames one second apart:
the two frames LEFT of the red line are just before a moment, the two frames RIGHT of it are just after.
For each strip decide whether the person's hand action changes at the red line (a new action starts: e.g. stop cutting and start
picking up a bowl, open a drawer, put something down, switch to another object).
Scale: 0 = same ongoing action, 1 = small variation of the same action, 2 = likely a new action, 3 = clearly a new action.
Also give a short "verb object" for before and after (e.g. "cut onion", "take plate", "none" if no hands).
Strips are numbered in the order attached, starting at 0.
Reply with JSON only: {{"strips": [{{"k": 0, "change": 0, "before": "verb object", "after": "verb object"}}, ...]}}"""


def strip(vid, i, frames):
    out = lab.WORK / "verify_strips" / vid / f"{i:05d}.jpg"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    idx = [min(max(0, j), len(frames) - 1) for j in (i - 2, i - 1, i, i + 1)]
    ims = [Image.open(frames[j]).convert("RGB") for j in idx]
    h = round(ims[0].height * CELL / ims[0].width)
    can = Image.new("RGB", (CELL * 4 + 6, h), "red")
    for k, im in enumerate(ims):
        can.paste(im.resize((CELL, h), Image.LANCZOS), (k * CELL + (6 if k >= 2 else 0), 0))
    can.save(out, quality=88)
    return out


def candidates(vid, dur, d):
    s = sc.cos_change(lab.emb(B16, vid), 3)
    picks = lab.pick(s, round(d * dur / 60), dur=dur)
    return [int(t + 0.5) for t in picks], s


def run_video(vid, x, run_dir, d, batch):
    vd = run_dir / vid
    ans_p = vd / "answers.json"
    if ans_p.exists():
        return json.loads(ans_p.read_text(encoding="utf-8"))
    frames = sorted((lab.WORK / "frames_1fps_640" / vid).glob("*.jpg"))
    cands, _ = candidates(vid, x["duration"], d)
    answers, usage = {}, {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "calls": 0, "wait_s": 0.0, "failed": 0}
    for c0 in range(0, len(cands), batch):
        part = cands[c0:c0 + batch]
        imgs = [strip(vid, i, frames) for i in part]
        val, rec = None, None
        for attempt in range(2):
            val, rec = rl.ask(vd / f"call{c0 // batch:04d}_try{attempt}", PROMPT.format(n=len(part)), imgs)
            u = rec.get("usage") or {}
            for k in ("input_tokens", "cached_input_tokens", "output_tokens"):
                usage[k] += u.get(k, 0) or 0
            usage["calls"] += 1
            usage["wait_s"] += rec["elapsed_s"]
            if val and isinstance(val.get("strips"), list):
                break
        got = {int(r.get("k", -1)): r for r in (val or {}).get("strips", []) if isinstance(r, dict)}
        for k, i in enumerate(part):
            if k in got:
                answers[i] = {"change": got[k].get("change"), "before": got[k].get("before"), "after": got[k].get("after")}
            else:
                usage["failed"] += 1
    out = {"candidates": cands, "answers": {str(k): v for k, v in answers.items()}, "usage": usage, "cand_per_min": d}
    vd.mkdir(parents=True, exist_ok=True)
    ans_p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--run", required=True)
    ap.add_argument("--cand", type=int, default=20)
    ap.add_argument("--batch", type=int, default=25)
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    data = lab.dataset(a.split)
    run_dir = lab.HERE / "runs" / f"verify_{a.run}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.json").write_text(json.dumps(vars(a) | {"prompt": PROMPT, "cell": CELL, "s1": f"{B16} w3"}, ensure_ascii=False, indent=1))
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        res = dict(zip(data, ex.map(lambda v: run_video(v, data[v], run_dir, a.cand, a.batch), data)))
    tot = {k: sum(r["usage"][k] for r in res.values()) for k in ("input_tokens", "cached_input_tokens", "output_tokens", "calls", "wait_s", "failed")}
    mins = sum(x["duration"] for x in data.values()) / 60
    tot.update(video_minutes=round(mins, 1), input_per_min=round(tot["input_tokens"] / mins), wall_s=round(time.time() - t0))
    (run_dir / "summary.json").write_text(json.dumps(tot, indent=1), encoding="utf-8")
    print(json.dumps(tot))


if __name__ == "__main__":
    main()
