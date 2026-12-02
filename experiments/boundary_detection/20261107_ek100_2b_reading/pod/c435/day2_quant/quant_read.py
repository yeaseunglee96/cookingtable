"""개발 10클립 382창을 vLLM으로 읽는다 (S15P31E109-435 2일차 양자화 비교, preregistration.md).

  python day2_quant/quant_read.py --model Qwen/Qwen3.5-2B --revision <sha> --tag 2b_bf16 --out day2_quant/runs/2b_bf16
  python day2_quant/quant_read.py --model /root/q/2b-fp8 --tag 2b_fp8 --out ...

1) 지연: 앞 16창을 한 창씩 차례로 읽는다(창당 p50·p95).
2) 처리량: 382창을 한 번에 넣는다. 형식이 틀린 창만 한 번 더 한 번에 묻는다(1일차 계약의 재시도 1회).
GPU 사용률·메모리·전력은 0.1초 간격으로 남긴다.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import vlm_read as vr  # noqa: E402


class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        import pynvml
        pynvml.nvmlInit()
        self.nv, self.h = pynvml, pynvml.nvmlDeviceGetHandleByIndex(0)
        self.rows, self.phase, self.stop = [], "load", threading.Event()

    def run(self):
        nv, h = self.nv, self.h
        while not self.stop.is_set():
            try:
                self.rows.append((round(time.monotonic(), 2), self.phase, nv.nvmlDeviceGetUtilizationRates(h).gpu,
                                  round(nv.nvmlDeviceGetMemoryInfo(h).used / 2**20), round(nv.nvmlDeviceGetPowerUsage(h) / 1000)))
            except Exception:
                pass
            time.sleep(0.1)

    def summary(self, ph):
        r = [x for x in self.rows if x[1] == ph]
        if not r:
            return {}
        u = sorted(x[2] for x in r)
        return dict(util_mean=round(sum(u) / len(u), 1), util_p50=u[len(u) // 2], mem_max_mib=max(x[3] for x in r),
                    power_mean_w=round(sum(x[4] for x in r) / len(r)))


def conv(v, ts):
    imgs = [vr.frame(v, t, 448) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = vr.PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", "3")
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def parse(text, ts):
    try:
        value = vr.first_json(text)
    except json.JSONDecodeError:
        value = None
    ok = vr.valid(value, list(range(1, len(ts) + 1)))
    rows = []
    for i, t in enumerate(ts):
        r = next((x for x in (value or {}).get("frames", []) if isinstance(x, dict) and x.get("id") == i + 1), None) if ok else None
        rows.append(dict(t=t, **({k: r.get(k, "") for k in ("verb", "object", "state", "visibility")} if r else
                                 dict(verb="", object="", state="", visibility="failed"))))
    return ok, rows


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="허브 이름 또는 로컬 폴더")
    ap.add_argument("--revision", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--quantization", default=None, help="vLLM 온라인 양자화(대체 경로일 때만, 예: fp8)")
    ap.add_argument("--order", default="natural", choices=["natural", "shuffle"])
    ap.add_argument("--latency-n", type=int, default=16)
    ap.add_argument("--max-new", type=int, default=1024)
    ap.add_argument("--max-num-seqs", type=int, default=None, help="27B처럼 선형 어텐션 상태 칸이 1,024보다 적을 때 낮춘다")
    ap.add_argument("--selection", default=None, help="클립 목록 JSON(videos). 없으면 개발10")
    ap.add_argument("--logprobs", type=int, default=0, help="토큰마다 상위 k개 확률을 함께 저장(증류용). 0이면 저장 안 함")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    import vllm
    from vllm import LLM, SamplingParams
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    clips = json.loads(pathlib.Path(args.selection).read_text(encoding="utf-8"))["videos"] if args.selection else vr.CLIPS
    wins = []
    for v in clips:
        _, ts_all = vr.frame_schedule(v, 3)
        wins += [(v, ts_all[i:i + 8]) for i in range(0, len(ts_all), 8)]
    smp = Sampler()
    smp.start()
    t0 = time.monotonic()
    kw = dict(model=args.model, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0)
    if args.revision:
        kw["revision"] = args.revision
    if args.quantization:
        kw["quantization"] = args.quantization
    if args.max_num_seqs:
        kw["max_num_seqs"] = args.max_num_seqs
    llm = LLM(**kw)
    load_s = round(time.monotonic() - t0, 1)
    sp = SamplingParams(temperature=0, max_tokens=args.max_new, logprobs=args.logprobs or None)
    ckw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    convs = {i: conv(v, ts) for i, (v, ts) in enumerate(wins)}

    smp.phase = "warmup"
    llm.chat([convs[0]], sp, **ckw)

    smp.phase = "latency"
    lat = []
    for i in range(min(args.latency_n, len(wins))):
        t = time.monotonic()
        o = llm.chat([convs[i]], sp, **ckw)[0]
        lat.append(dict(win=i, wall_s=round(time.monotonic() - t, 3), out_tokens=len(o.outputs[0].token_ids)))

    smp.phase = "throughput"
    order = list(range(len(wins)))
    if args.order == "shuffle":
        random.Random(435).shuffle(order)
    t = time.monotonic()
    outs = llm.chat([convs[i] for i in order], sp, **ckw)
    tp_s = time.monotonic() - t
    res = {}
    for i, o in zip(order, outs):
        ok, rows = parse(o.outputs[0].text, wins[i][1])
        res[i] = dict(clip=wins[i][0], t0=wins[i][1][0], ok=ok, retried=False, out_tokens=len(o.outputs[0].token_ids),
                      in_tokens=len(o.prompt_token_ids), hit_max=len(o.outputs[0].token_ids) >= args.max_new, rows=rows,
                      text=None if ok else o.outputs[0].text[:2000])
        if args.logprobs and o.outputs[0].logprobs:  # 토큰마다 상위 k개 (토큰 id: logprob)
            res[i]["logprobs"] = [{str(t): round(lp.logprob, 4) for t, lp in step.items()} for step in o.outputs[0].logprobs]
            res[i]["token_ids"] = list(o.outputs[0].token_ids)
    smp.phase = "retry"
    bad = [i for i in order if not res[i]["ok"]]
    retry_s = 0.0
    if bad:
        t = time.monotonic()
        outs2 = llm.chat([convs[i] for i in bad], sp, **ckw)
        retry_s = time.monotonic() - t
        for i, o in zip(bad, outs2):
            ok, rows = parse(o.outputs[0].text, wins[i][1])
            res[i].update(retried=True, ok=ok, retry_out_tokens=len(o.outputs[0].token_ids))
            if ok:
                res[i].update(rows=rows, text=None)
    smp.phase = "end"
    time.sleep(0.3)
    smp.stop.set()
    with open(out / "outputs.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for i in range(len(wins)):
            f.write(json.dumps(dict(win=i, **res[i]), ensure_ascii=False) + "\n")
    walls = [x["wall_s"] for x in lat]
    n_out = sum(r["out_tokens"] + r.get("retry_out_tokens", 0) for r in res.values())
    summ = dict(selection=args.selection, logprobs=args.logprobs, tag=args.tag, model=args.model, revision=args.revision, quantization=args.quantization, order=args.order, max_num_seqs=args.max_num_seqs,
                vllm=vllm.__version__, windows=len(wins), load_s=load_s,
                latency=dict(n=len(lat), p50_s=pct(walls, 50), p95_s=pct(walls, 95), mean_out_tokens=round(sum(x["out_tokens"] for x in lat) / len(lat), 1)),
                throughput=dict(first_pass_s=round(tp_s, 2), retry_s=round(retry_s, 2), total_s=round(tp_s + retry_s, 2),
                                windows_per_min=round(len(wins) * 60 / (tp_s + retry_s), 1), out_tokens=n_out,
                                agg_tok_s=round(n_out / (tp_s + retry_s), 1)),
                format=dict(failed_first=len(bad), failed_final=sum(not r["ok"] for r in res.values()),
                            hit_max=sum(r["hit_max"] for r in res.values())),
                gpu={p: smp.summary(p) for p in ("load", "warmup", "latency", "throughput", "retry")}, latency_rows=lat)
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (out / "gpu_samples.tsv").write_text("t\tphase\tutil\tmem_mib\tpower_w\n" + "\n".join("\t".join(map(str, r)) for r in smp.rows),
                                         encoding="utf-8", newline="\n")
    print("summary", json.dumps({k: summ[k] for k in ("tag", "load_s", "latency", "throughput", "format")}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
