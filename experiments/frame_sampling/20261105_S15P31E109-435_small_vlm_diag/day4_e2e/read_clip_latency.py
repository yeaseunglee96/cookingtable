"""영상 한 편을 사용자가 올렸을 때의 판독 시간: 클립의 창을 한 번에 넣고 끝날 때까지 잰다 (S15P31E109-480).

  python day4_e2e/read_clip_latency.py --model Qwen/Qwen3.5-2B --revision <sha> --tag 2b_bf16 --out day4_e2e/runs/latency/2b_bf16.json

프롬프트·3초·448px·8장 창·탐욕 생성은 2일차와 같다. 다른 사용자가 없는 상태(한 영상씩 차례로)의 값이다.
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
import vlm_read as vr  # noqa: E402
from quant_read import conv, parse  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--max-num-seqs", type=int, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    t0 = time.monotonic()
    kw = dict(model=a.model, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0)
    if a.revision:
        kw["revision"] = a.revision
    if a.max_num_seqs:
        kw["max_num_seqs"] = a.max_num_seqs
    llm = LLM(**kw)
    load_s = round(time.monotonic() - t0, 1)
    sp = SamplingParams(temperature=0, max_tokens=1024)
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    _, ts = vr.frame_schedule(vr.CLIPS[-1], 3)
    llm.chat([conv(vr.CLIPS[-1], ts[:8])], sp, **ck)  # 예열
    res = dict(tag=a.tag, model=a.model, load_s=load_s, clips={})
    for v in vr.CLIPS:
        n, ts_all = vr.frame_schedule(v, 3)
        wins = [ts_all[i:i + 8] for i in range(0, len(ts_all), 8)]
        convs = [conv(v, w) for w in wins]
        t = time.monotonic()
        outs = llm.chat(convs, sp, **ck)
        wall = time.monotonic() - t
        bad = [i for i, (o, w) in enumerate(zip(outs, wins)) if not parse(o.outputs[0].text, w)[0]]
        retry = 0.0
        if bad:
            t = time.monotonic(); llm.chat([convs[i] for i in bad], sp, **ck); retry = time.monotonic() - t
        res["clips"][v] = dict(seconds=n, windows=len(wins), first_pass_s=round(wall, 2), retry_s=round(retry, 2),
                               total_s=round(wall + retry, 2), failed_first=len(bad), sec_per_10min_video=round((wall + retry) / n * 600, 1))
        print(v, json.dumps(res["clips"][v]), flush=True)
    tn = sum(c["seconds"] for c in res["clips"].values()); tt = sum(c["total_s"] for c in res["clips"].values())
    res["total"] = dict(video_s=tn, read_s=round(tt, 1), sec_per_10min_video=round(tt / tn * 600, 1))
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("total", json.dumps(res["total"]), flush=True)


if __name__ == "__main__":
    main()
