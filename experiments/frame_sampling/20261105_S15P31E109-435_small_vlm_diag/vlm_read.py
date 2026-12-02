"""소형 VLM 판독 (S15P31E109-435). 실행 계약은 preregistration.md 「0일차 등록」.

  python vlm_read.py --model 2B --run local_2b --clips ai100-499881c091ea
  python vlm_read.py --model 0.8B --run local_08b --limit-windows 3      (동작 확인)

같은 코드를 이 PC(RTX 4050)와 Runpod(L40S·A100)에서 쓴다. 장치·버전·모델 리비전은 runs/<run>/env.json에 남긴다.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
WS = pathlib.Path(os.environ.get("WS", HERE.parents[3]))
FRAMES = pathlib.Path(os.environ.get("FRAMES_DIR", WS / "shared-data/ai100/frames_1fps_640"))
CLIPS = json.loads((HERE / "selection_dev10.json").read_text(encoding="utf-8"))["videos"]
MODELS = {"0.8B": "Qwen/Qwen3.5-0.8B", "2B": "Qwen/Qwen3.5-2B", "27B": "Qwen/Qwen3.5-27B"}
REVISIONS = json.loads((HERE / "model_revisions.json").read_text(encoding="utf-8"))
PROMPT = (HERE / "prompt_read.txt").read_text(encoding="utf-8")
VIS = {"observed", "uncertain", "not_visible"}


def frame_schedule(v, every):
    """파일명의 초를 사용한다. 희소 업로드에서도 원래 3초 간격 전체를 판독한다."""
    available = {int(p.stem) for p in (FRAMES / v).glob("*.jpg")}
    if not available:
        raise ValueError(f"입력 프레임이 없습니다: {v}")
    manifest_path = os.environ.get("FRAMES_MANIFEST")
    if manifest_path:
        manifest = json.loads(pathlib.Path(manifest_path).read_text(encoding="utf-8"))
        seconds = manifest["clips"][v]["seconds"]
    else:
        seconds = max(available) + 1
    timestamps = list(range(0, seconds, every))
    missing = set(timestamps) - available
    if missing:
        raise ValueError(f"필수 프레임 누락: {v}: {sorted(missing)}")
    return seconds, timestamps


def first_json(text):
    """코드 블록 안 JSON을 우선 읽는다. 행 배열만 온 경우 {"frames": 배열}로 받는다(동작 확인 뒤 등록한 해석 규칙)."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = (m.group(1) if m else text).strip()
    for pat in (r"\{.*\}", r"\[.*\]"):
        if body.startswith(pat[1]) or not m:
            mm = re.search(pat, body, re.S)
            if mm:
                try:
                    v = json.loads(mm.group(0))
                except json.JSONDecodeError:
                    continue
                return {"frames": v} if isinstance(v, list) else v
    return None


def valid(value, ids):
    if not isinstance(value, dict) or not isinstance(value.get("frames"), list):
        return False
    got = [r.get("id") for r in value["frames"] if isinstance(r, dict)]
    try:  # id 누락(None)·타입 섞임은 형식 실패로 본다(계약: 재시도 후 failed)
        same = sorted(got) == sorted(ids)
    except TypeError:
        return False
    return same and all(isinstance(r, dict) and r.get("visibility") in VIS for r in value["frames"])


def load(model_key, device):
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    repo = MODELS[model_key]
    t0 = time.monotonic()
    proc = AutoProcessor.from_pretrained(repo, revision=REVISIONS[repo])
    model = Qwen3_5ForConditionalGeneration.from_pretrained(repo, revision=REVISIONS[repo], dtype=torch.bfloat16)  # accelerate 없이
    model.to(device).eval()
    return proc, model, round(time.monotonic() - t0, 2)


def frame(v, t, width):
    from PIL import Image
    im = Image.open(FRAMES / v / f"{t:05d}.jpg").convert("RGB")
    return im.resize((width, round(im.height * width / im.width / 2) * 2), Image.LANCZOS)


def read_window(proc, model, v, ts, args):
    import torch
    t0 = time.monotonic()
    imgs = [frame(v, t, args.width) for t in ts]
    t_frames = time.monotonic() - t0
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    content = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(args.every))}]
    msgs = [{"role": "user", "content": content}]
    inputs = proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
                                      enable_thinking=False).to(model.device)
    n_in = int(inputs["input_ids"].shape[1])
    tries = []
    value = None
    for attempt in range(1 + args.retries):
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        t1 = time.monotonic()
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=args.max_new, do_sample=False)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        gen = out[0, n_in:]
        text = proc.decode(gen, skip_special_tokens=True)
        try:
            value = first_json(text)
        except json.JSONDecodeError:
            value = None
        ok = valid(value, list(range(1, len(ts) + 1)))
        tries.append(dict(attempt=attempt, gen_s=round(time.monotonic() - t1, 3), out_tokens=int(gen.shape[0]),
                          hit_max=int(gen.shape[0]) >= args.max_new, ok=ok, text=text if not ok else None))
        if ok:
            break
        value = None
    rows = []
    for i, t in enumerate(ts):
        r = next((x for x in (value or {}).get("frames", []) if isinstance(x, dict) and x.get("id") == i + 1), None)
        rows.append(dict(t=t, **({k: r.get(k, "") for k in ("verb", "object", "state", "visibility")} if r else
                                 dict(verb="", object="", state="", visibility="failed"))))
    return rows, dict(clip=v, ts=ts, in_tokens=n_in, frame_s=round(t_frames, 3), tries=tries, ok=tries[-1]["ok"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=MODELS)
    ap.add_argument("--run", required=True)
    ap.add_argument("--clips", nargs="*")
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--window", type=int, default=8)
    ap.add_argument("--width", type=int, default=448)
    ap.add_argument("--max-new", type=int, default=1024)
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--limit-windows", type=int, default=0, help="동작 확인용. 클립당 앞 N개 창만")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import torch
    import transformers
    schedules = {v: frame_schedule(v, args.every) for v in args.clips or CLIPS}
    out = HERE / "runs" / args.run
    out.mkdir(parents=True, exist_ok=True)
    proc, model, load_s = load(args.model, args.device)
    env = dict(model=MODELS[args.model], revision=REVISIONS[MODELS[args.model]], dtype="bfloat16", thinking=False, greedy=True,
               max_new=args.max_new, every=args.every, window=args.window, width=args.width, retries=args.retries,
               gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu", torch=torch.__version__,
               transformers=transformers.__version__, load_s=load_s, args=vars(args))
    (out / "env.json").write_text(json.dumps(env, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    # 예열: 첫 창 한 번(기록은 따로)
    first = (args.clips or CLIPS)[0]
    t0 = time.monotonic()
    read_window(proc, model, first, list(range(0, args.every * args.window, args.every)), args)
    env["warmup_s"] = round(time.monotonic() - t0, 2)
    (out / "env.json").write_text(json.dumps(env, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    for v in args.clips or CLIPS:
        n, ts_all = schedules[v]
        wins = [ts_all[i:i + args.window] for i in range(0, len(ts_all), args.window)]
        if args.limit_windows:
            wins = wins[:args.limit_windows]
        labels, calls = [], []
        t0 = time.monotonic()
        for ts in wins:
            rows, rec = read_window(proc, model, v, ts, args)
            labels += rows
            calls.append(rec)
        wall = round(time.monotonic() - t0, 2)
        d = out / v
        d.mkdir(exist_ok=True)
        (d / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        (d / "calls.json").write_text(json.dumps(calls, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        summ = dict(clip=v, seconds=n, frames=len(labels), windows=len(wins), wall_s=wall,
                    gen_s=round(sum(t["gen_s"] for c in calls for t in c["tries"]), 2),
                    frame_s=round(sum(c["frame_s"] for c in calls), 2),
                    failed_windows=sum(not c["ok"] for c in calls), retried_windows=sum(len(c["tries"]) > 1 for c in calls),
                    hit_max=sum(t["hit_max"] for c in calls for t in c["tries"]),
                    in_tokens=sum(c["in_tokens"] for c in calls) // max(1, len(calls)),
                    out_tokens=sum(t["out_tokens"] for c in calls for t in c["tries"]),
                    visibility={k: sum(r["visibility"] == k for r in labels) for k in ("observed", "uncertain", "not_visible", "failed")})
        (d / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print(json.dumps(summ, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
