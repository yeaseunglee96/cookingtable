"""같은 창을 vLLM으로 읽어 HF generate와 속도를 비교한다 (S15P31E109-435 2일차 원인 확인).

vLLM은 CUDA 그래프와 연속 배치를 쓰므로, 토큰마다의 실행 오버헤드가 원인이라면 여기서 크게 빨라진다.
메시지·프롬프트·이미지(448px)·탐욕 생성·출력 상한은 probe.py와 같다.

  python day2_probe/vllm_probe.py --model 2B --windows 32 --out day2_probe/runs/vllm_2b
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import vlm_read as vr  # noqa: E402


def conv(v, ts, every):
    imgs = [vr.frame(v, t, 448) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = vr.PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(every))
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=vr.MODELS)
    ap.add_argument("--clip", default="ai100-499881c091ea")
    ap.add_argument("--windows", type=int, default=32)
    ap.add_argument("--b1", type=int, default=4, help="한 창씩 차례로 읽을 창 수")
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--max-new", type=int, default=1024)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    import vllm
    from vllm import LLM, SamplingParams
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    _, ts_all = vr.frame_schedule(args.clip, args.every)
    wins = [ts_all[i:i + 8] for i in range(0, len(ts_all), 8)][:args.windows]
    repo = vr.MODELS[args.model]
    t0 = time.monotonic()
    llm = LLM(model=repo, revision=vr.REVISIONS[repo], max_model_len=4096, limit_mm_per_prompt={"image": 8},
              gpu_memory_utilization=0.85, seed=0)
    load_s = round(time.monotonic() - t0, 1)
    sp = SamplingParams(temperature=0, max_tokens=args.max_new)
    kw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)

    def run(convs, ws):
        t = time.monotonic()
        outs = llm.chat(convs, sp, **kw)
        wall = time.monotonic() - t
        rows = []
        for o, ts in zip(outs, ws):
            text = o.outputs[0].text
            rows.append(dict(in_tokens=len(o.prompt_token_ids), out_tokens=len(o.outputs[0].token_ids),
                             ok=vr.valid(vr.first_json(text), list(range(1, len(ts) + 1)))))
        return wall, rows

    convs = [conv(args.clip, ts, args.every) for ts in wins]
    run(convs[:1], wins[:1])  # 예열
    res = dict(vllm=vllm.__version__, model=repo, load_s_incl_graph_capture=load_s, windows=len(wins))
    b1 = []
    for c, w in zip(convs[:args.b1], wins[:args.b1]):
        wall, (r,) = run([c], [w])
        b1.append(dict(wall_s=round(wall, 3), tok_s=round(r["out_tokens"] / wall, 1), **r))
        print("vllm b1", json.dumps(b1[-1]), flush=True)
    res["b1"] = b1
    wall, rows = run(convs, wins)
    n = sum(r["out_tokens"] for r in rows)
    res["all"] = dict(wall_s=round(wall, 2), out_tokens=n, agg_tok_s=round(n / wall, 1), windows_per_min=round(len(rows) * 60 / wall, 1),
                      ok=sum(r["ok"] for r in rows), in_tokens_p50=sorted(r["in_tokens"] for r in rows)[len(rows) // 2])
    print("vllm all", json.dumps(res["all"]), flush=True)
    (out_dir / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
