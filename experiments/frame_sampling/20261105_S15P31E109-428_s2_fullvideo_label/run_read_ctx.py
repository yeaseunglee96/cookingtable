"""S15P31E109-428 14절: 64장 묶음 이음새 맥락을 지시문으로 넘기는 판독(Luna, -399 read_luna.codex_call 재사용).

변형(variant)
- ctx : 묶음 앞뒤로 같은 선택의 사진 2장씩을 "context, 출력하지 말 것"으로 함께 보낸다(정답 생성기의 앞뒤 2초 context와 같은 생각).
- prev: 앞 묶음의 마지막 구간 라벨·설명을 "글 참고용, 근거 아님"으로 넘긴다. 한 클립 안의 호출은 순서대로 한다.
- both: ctx + prev
지시문의 나머지(정답 생성 지시문, 떨어진 초 문장)와 해상도·묶음 크기(480p, 64장)는 run_read.py와 같다.
실행: python run_read_ctx.py --clips <clip12>... --conds U4 --variants ctx prev both --run test --workers 8
산출: runs/<run>/<clip>/480p_b64_<조건>_<variant>/ (call_###/…, segments.json, receipt.json)
"""
import argparse
import concurrent.futures as cf
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "20261103_S15P31E109-399_s2_ai100_s1margin"))
import read_luna  # noqa: E402
from read import prompt  # noqa: E402  정답 생성과 같은 지시문

read_luna.HERE = HERE
RES, BATCH, NCTX = 480, 64, 2


def build_text(core, before, after, prev):
    start, end = core[0], core[-1] + 1
    text = prompt(start, end, RES)
    shown = before + core + after
    text += f"\nThe attached images are, in order, the frames at t = {json.dumps(shown)} seconds."
    if core != list(range(start, end)):
        text += " These frames are not contiguous; follow each timestamp and keep a label until the next frame shows a change."
    if before or after:
        text += (f" Frames at t = {json.dumps(before + after)} are context from the neighbouring windows: use them as evidence "
                 f"for what continues across the window edges, but output segments only for the core [{start}, {end}).")
    if prev:
        text += ("\nPrevious window (not ground truth, wording reference only): it ended with label "
                 f"{json.dumps(prev.get('label', ''))}, described as {json.dumps(prev.get('description', ''))}. "
                 "If the same cooking stage clearly continues at the start of this window, reuse that label verbatim; "
                 "if the frames show a different stage, label what is visible.")
    return text, shown


def ask(folder, text, shown, frames_dir, core):
    done = folder / "receipt.json"
    if done.exists():
        rec = json.loads(done.read_text(encoding="utf-8"))
        if rec.get("ok"):
            return rec
        done.rename(folder / f"receipt.failed-{int(done.stat().st_mtime)}.json")
    rec = read_luna.codex_call(folder, text, [frames_dir / f"{t:04d}.jpg" for t in shown])
    rec.update(core=[core[0], core[-1] + 1], seconds=core, shown=shown)
    done.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def run_condition(run, clip, cond, variant, seconds):
    frames_dir = HERE / "cache" / clip / f"{RES}p" / "frames"
    out = HERE / "runs" / run / clip / f"{RES}p_b{BATCH}_{cond}_{variant}"
    batches = [seconds[i:i + BATCH] for i in range(0, len(seconds), BATCH)]
    recs, prev = [], None
    for i, core in enumerate(batches):
        before = batches[i - 1][-NCTX:] if variant in ("ctx", "both") and i > 0 else []
        after = batches[i + 1][:NCTX] if variant in ("ctx", "both") and i + 1 < len(batches) else []
        text, shown = build_text(core, before, after, prev if variant in ("prev", "both") else None)
        folder = out / f"call_{i:03d}"
        rec = ask(folder, text, shown, frames_dir, core)
        recs.append(rec)
        if rec.get("quota_or_auth_error"):
            break
        p = folder / "parsed.json"
        segs = json.loads(p.read_text(encoding="utf-8")).get("segments", []) if p.exists() else []
        prev = segs[-1] if segs else None
    segs = []
    for i in range(len(recs)):
        p = out / f"call_{i:03d}" / "parsed.json"
        if p.exists():
            core = recs[i]["core"]
            segs += [s for s in json.loads(p.read_text(encoding="utf-8")).get("segments", [])
                     if core[0] <= float(s.get("start_s", core[0])) < core[1]]  # context 구간 출력은 버린다
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in recs)
    summary = dict(clip=clip, res=RES, batch=BATCH, selection=f"{cond}_{variant}", variant=variant, frames=len(seconds),
                   images_sent=sum(r.get("images", 0) for r in recs), calls=len(recs), ok_calls=sum(r.get("ok", False) for r in recs),
                   quota_stop=any(r.get("quota_or_auth_error") for r in recs), input_tokens=tok("input_tokens"),
                   cached_input_tokens=tok("cached_input_tokens"), output_tokens=tok("output_tokens"),
                   elapsed_s=round(sum(r.get("elapsed_s", 0) for r in recs), 1), requested_model=read_luna.MODEL,
                   reasoning_effort=read_luna.EFFORT, code_sha=read_luna.code_sha())
    out.mkdir(parents=True, exist_ok=True)
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "receipt.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", nargs="+", required=True)
    ap.add_argument("--conds", nargs="+", required=True)
    ap.add_argument("--variants", nargs="+", required=True, choices=["ctx", "prev", "both"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    sels = {c: json.loads((HERE / "selections" / "test" / f"{c}.json").read_text()) for c in a.conds}
    jobs = [(a.run, clip, c, v, sels[c][clip]) for clip in a.clips for c in a.conds for v in a.variants if sels[c].get(clip)]
    stop = False
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(run_condition, *j) for j in jobs]
        for fut in cf.as_completed(futs):
            s = fut.result()
            print(f"DONE {s['clip']} {s['selection']} ok={s['ok_calls']}/{s['calls']} in={s['input_tokens']}", flush=True)
            if s["quota_stop"] and not stop:
                stop = True
                print("STOP: quota/auth", flush=True)
                for f in futs:
                    f.cancel()


if __name__ == "__main__":
    main()
