"""서빙 카드 비교 (S15P31E109-435 3일차). 같은 2B 모델을 카드별로 띄워 동시 요청 수에 따른 지연·처리량·VRAM·시작 시간을 잰다.

  python day3_serving/serve_bench.py --model /root/q/2b-fp8 --tag 2b_fp8 --gpu-util 0.85 --out day3_serving/runs/<카드>/2b_fp8_u85

- 창: 개발10 382창 중 앞쪽 64창(1일차와 같은 프롬프트·3초·448px·8장 창, 탐욕 생성, 출력 상한 1,024)
- 동시 요청 N = 1, 4, 16, 64: N창을 한 번에 넣고, 끝날 때까지의 시간 = 그 부하에서의 창당 지연(최악), N/시간 = 처리량
- 시작 시간: 이 스크립트 자체의 엔진 준비 시간(load_s). 같은 컨테이너에서 두 번째 실행하면 컴파일 캐시가 있는 시작 시간이 된다
- VRAM: vLLM 로그(가중치·KV 캐시·동시 처리 한도)와 nvidia-ml-py 0.1초 기록
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
import vlm_read as vr  # noqa: E402
from quant_read import Sampler, conv, parse, pct  # noqa: E402  2일차와 같은 메시지·해석 규칙


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--gpu-util", type=float, default=0.85)
    ap.add_argument("--levels", default="1,4,16,64")
    ap.add_argument("--reps", type=int, default=2, help="동시 요청 수마다 반복 횟수(서로 다른 창)")
    ap.add_argument("--max-num-seqs", type=int, default=128)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    import vllm
    from vllm import LLM, SamplingParams
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    wins = []
    for v in vr.CLIPS:
        _, ts_all = vr.frame_schedule(v, 3)
        wins += [(v, ts_all[i:i + 8]) for i in range(0, len(ts_all), 8)]
    wins = wins[:256]
    convs = [conv(v, ts) for v, ts in wins]
    smp = Sampler()
    smp.start()
    t0 = time.monotonic()
    kw = dict(model=args.model, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=args.gpu_util,
              seed=0, max_num_seqs=args.max_num_seqs)
    if args.revision:
        kw["revision"] = args.revision
    llm = LLM(**kw)
    load_s = round(time.monotonic() - t0, 1)
    sp = SamplingParams(temperature=0, max_tokens=1024)
    ckw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    smp.phase = "warmup"
    llm.chat([convs[0]], sp, **ckw)
    levels, cursor = [], 1
    for n in [int(x) for x in args.levels.split(",")]:
        reps = []
        for r in range(args.reps):
            idx = [(cursor + i) % len(wins) for i in range(n)]
            cursor += n
            smp.phase = f"n{n}"
            t = time.monotonic()
            outs = llm.chat([convs[i] for i in idx], sp, **ckw)
            wall = time.monotonic() - t
            ok = sum(parse(o.outputs[0].text, wins[i][1])[0] for o, i in zip(outs, idx))
            toks = sum(len(o.outputs[0].token_ids) for o in outs)
            reps.append(dict(wall_s=round(wall, 3), ok=ok, out_tokens=toks))
        walls = [x["wall_s"] for x in reps]
        levels.append(dict(concurrency=n, reps=reps, wall_p50_s=pct(walls, 50), windows_per_min=round(n * 60 / (sum(walls) / len(walls)), 1),
                           tok_s=round(sum(x["out_tokens"] for x in reps) / sum(walls), 1), ok=sum(x["ok"] for x in reps), n_total=n * len(reps),
                           gpu=smp.summary(f"n{n}")))
        print("level", json.dumps(levels[-1]), flush=True)
    smp.phase = "end"
    time.sleep(0.3)
    smp.stop.set()
    import pynvml
    h = pynvml.nvmlDeviceGetHandleByIndex(0)
    summ = dict(tag=args.tag, model=args.model, gpu=pynvml.nvmlDeviceGetName(h), gpu_total_mib=round(pynvml.nvmlDeviceGetMemoryInfo(h).total / 2**20),
                gpu_util_setting=args.gpu_util, vllm=vllm.__version__, load_s=load_s, levels=levels,
                mem_max_mib=max((x[3] for x in smp.rows), default=None))
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("summary", json.dumps({k: summ[k] for k in ("tag", "gpu", "load_s", "mem_max_mib")}), flush=True)


if __name__ == "__main__":
    main()
