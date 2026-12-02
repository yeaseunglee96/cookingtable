"""생성 속도 병목 원인 확인 (S15P31E109-435 2일차).

1일차에는 2B와 0.8B가 둘 다 약 38토큰/초로 같았다. 이미지 읽기는 0.9%뿐이었다.
이 스크립트는 같은 창을 아래 방식으로 다시 읽고, 무엇이 시간을 잡아먹는지 나눠 잰다.

  b1        1일차와 같은 배치 1 생성 (입력 처리·출력 생성 시간 분리)
  profile   64토큰 생성 한 번을 프로파일러로 보고, GPU가 실제로 바쁜 비율을 잰다
  batch_k   창 k개를 한 번에 생성 (k = 2, 4, 8)

GPU 사용률·VRAM·전력은 0.1초 간격으로 따로 기록한다(nvidia-ml-py).

  python day2_probe/probe.py --model 2B --clip ai100-499881c091ea --windows 8 --out day2_probe/runs/local_2b
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import vlm_read as vr  # noqa: E402  1일차 코드 그대로 (프레임·프롬프트·검사 규칙)


class GpuSampler:
    """0.1초 간격으로 GPU 사용률(%)·사용 메모리(MiB)·전력(W)을 기록한다. 구간 이름을 붙여 나중에 나눠 본다."""

    def __init__(self, interval=0.1):
        import pynvml
        pynvml.nvmlInit()
        self.nv = pynvml
        self.h = pynvml.nvmlDeviceGetHandleByIndex(0)
        self.interval = interval
        self.rows = []
        self.phase = "idle"
        self._stop = threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        nv, h = self.nv, self.h
        def safe(f, default=-1):
            try:
                return f()
            except Exception:  # 노트북 GPU 등에서 일부 값이 지원되지 않으면 -1로 남긴다
                return default
        while not self._stop.is_set():
            util = safe(lambda: nv.nvmlDeviceGetUtilizationRates(h).gpu)
            mem = safe(lambda: round(nv.nvmlDeviceGetMemoryInfo(h).used / 2**20))
            pw = safe(lambda: round(nv.nvmlDeviceGetPowerUsage(h) / 1000, 1))
            self.rows.append((round(time.monotonic(), 3), self.phase, util, mem, pw))
            time.sleep(self.interval)

    def start(self):
        self.t.start()
        return self

    def stop(self):
        self._stop.set()
        self.t.join()

    def summary(self, phase):
        r = [x for x in self.rows if x[1] == phase]
        if not r:
            return {}
        util = sorted(x[2] for x in r)
        return dict(samples=len(r), util_mean=round(sum(util) / len(util), 1), util_p50=util[len(util) // 2],
                    mem_max_mib=max(x[3] for x in r), power_mean_w=round(sum(x[4] for x in r) / len(r), 1))


def sync():
    import torch
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def build_inputs(proc, model, batch, every):
    """batch = [(clip, ts), ...]. 1일차와 같은 메시지를 만든다. 여러 창이면 왼쪽 채움으로 묶는다."""
    msgs = []
    for v, ts in batch:
        imgs = [vr.frame(v, t, 448) for t in ts]
        lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
        text = vr.PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(every))
        msgs.append([{"role": "user", "content": [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": text}]}])
    kw = dict(add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
    if len(msgs) == 1:
        return proc.apply_chat_template(msgs[0], **kw).to(model.device)
    proc.tokenizer.padding_side = "left"
    return proc.apply_chat_template(msgs, processor_kwargs=dict(padding=True), **kw).to(model.device)


def gen(model, inputs, max_new):
    import torch
    sync()
    t = time.monotonic()
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=max_new, do_sample=False)
    sync()
    return out, time.monotonic() - t


def count_new(proc, out, n_in):
    """줄마다 새로 만든 토큰 수(끝 토큰까지, 그 뒤 채움 제외)."""
    tok = proc.tokenizer
    stop = {tok.pad_token_id, tok.eos_token_id}
    counts, texts = [], []
    for row in out[:, n_in:].tolist():
        n = 0
        for x in row:
            n += 1
            if x in stop:
                break
        counts.append(n)
        texts.append(tok.decode(row[:n], skip_special_tokens=True))
    return counts, texts


def phase_b1(proc, model, wins, args, sampler):
    sampler.phase = "b1"
    rows = []
    for v, ts in wins:
        t0 = time.monotonic()
        inputs = build_inputs(proc, model, [(v, ts)], args.every)
        prep = time.monotonic() - t0
        n_in = int(inputs["input_ids"].shape[1])
        _, prefill = gen(model, inputs, 1)          # 입력 처리(prefill) + 첫 토큰
        out, total = gen(model, inputs, args.max_new)
        (n_out,), (text,) = count_new(proc, out, n_in)
        ok = vr.valid(vr.first_json(text), list(range(1, len(ts) + 1)))
        dec = max(total - prefill, 1e-6)
        rows.append(dict(clip=v, t0=ts[0], in_tokens=n_in, out_tokens=n_out, prep_s=round(prep, 3), prefill_s=round(prefill, 3),
                         gen_s=round(total, 3), decode_tok_s=round((n_out - 1) / dec, 1), ok=ok))
        print("b1", json.dumps(rows[-1], ensure_ascii=False), flush=True)
    return rows


def phase_profile(proc, model, win, args, out_dir, sampler):
    import torch
    from torch.profiler import ProfilerActivity, profile
    sampler.phase = "profile"
    inputs = build_inputs(proc, model, [win], args.every)
    n_new = 64
    gen(model, inputs, n_new)  # 한 번 데우기
    sync()
    with profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as prof:
        out, wall = gen(model, inputs, n_new)
    ev = prof.key_averages()
    # 장치에서 실제로 돈 커널 시간의 합(겹침 무시, 바쁜 비율의 위쪽 추정값)
    dev_us = sum(getattr(e, "self_device_time_total", getattr(e, "self_cuda_time_total", 0)) for e in ev)
    launches = sum(e.count for e in ev if e.key in ("cudaLaunchKernel", "cuLaunchKernel", "cudaLaunchKernelExC"))
    n_in = int(inputs["input_ids"].shape[1])
    (n_out,), _ = count_new(proc, out, n_in)
    (out_dir / "profile_top_cpu.txt").write_text(ev.table(sort_by="self_cpu_time_total", row_limit=30), encoding="utf-8")
    (out_dir / "profile_top_gpu.txt").write_text(ev.table(sort_by="self_device_time_total", row_limit=30), encoding="utf-8")
    res = dict(new_tokens=n_out, wall_s=round(wall, 3), device_busy_s=round(dev_us / 1e6, 3),
               device_busy_ratio=round(dev_us / 1e6 / wall, 3), kernel_launches=launches,
               launches_per_token=round(launches / max(1, n_out), 1), ms_per_token=round(wall * 1000 / max(1, n_out), 2))
    print("profile", json.dumps(res), flush=True)
    return res


def phase_batch(proc, model, wins, k, args, sampler):
    import torch
    sampler.phase = f"batch_{k}"
    torch.cuda.reset_peak_memory_stats()
    res = []
    for i in range(0, len(wins) - k + 1, k):
        group = wins[i:i + k]
        try:
            inputs = build_inputs(proc, model, group, args.every)
            n_in = int(inputs["input_ids"].shape[1])
            out, wall = gen(model, inputs, args.max_new)
        except Exception as e:  # 묶음이 안 되는 경우도 결과로 남긴다
            res.append(dict(k=k, error=f"{type(e).__name__}: {str(e)[:300]}"))
            print("batch", k, "실패", res[-1]["error"], flush=True)
            break
        counts, texts = count_new(proc, out, n_in)
        oks = [vr.valid(vr.first_json(t), list(range(1, len(ts) + 1))) for t, (_, ts) in zip(texts, group)]
        res.append(dict(k=k, wall_s=round(wall, 3), out_tokens=counts, ok=oks, agg_tok_s=round(sum(counts) / wall, 1),
                        windows_per_min=round(k * 60 / wall, 2)))
        print("batch", json.dumps(res[-1]), flush=True)
    return res, round(torch.cuda.max_memory_allocated() / 2**20)


def phase_static(proc, model, wins, args, sampler):
    """고정 캐시 + torch.compile(reduce-overhead)로 토큰마다의 커널 실행 오버헤드를 줄여 본다(CUDA 그래프).
    혼합 캐시(선형+풀 어텐션) 모델이라 안 될 수 있다. 실패도 결과로 남긴다."""
    import torch
    sampler.phase = "static"
    res = dict(max_new=128)
    try:
        t0 = time.monotonic()
        model.forward = torch.compile(model.forward, mode="reduce-overhead", fullgraph=False)
        for i, w in enumerate(wins[:3]):
            inputs = build_inputs(proc, model, [w], args.every)
            n_in = int(inputs["input_ids"].shape[1])
            sync()
            t = time.monotonic()
            with torch.no_grad():
                out = model.generate(**inputs, max_new_tokens=128, do_sample=False, cache_implementation="static")
            sync()
            wall = time.monotonic() - t
            (n,), _ = count_new(proc, out, n_in)
            res[f"run{i}"] = dict(wall_s=round(wall, 3), out_tokens=n, tok_s=round(n / wall, 1))
            print("static", i, json.dumps(res[f"run{i}"]), flush=True)
        res["total_s_incl_compile"] = round(time.monotonic() - t0, 1)
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {str(e)[:400]}"
        print("static 실패", res["error"], flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=vr.MODELS)
    ap.add_argument("--clip", default="ai100-499881c091ea")
    ap.add_argument("--windows", type=int, default=8, help="b1·묶음에 쓸 앞쪽 창 수")
    ap.add_argument("--batches", default="2,4,8")
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--max-new", type=int, default=1024)
    ap.add_argument("--out", required=True)
    ap.add_argument("--static", action="store_true", help="마지막에 고정 캐시+컴파일 단계도 잰다(모델을 바꾸므로 맨 끝)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import torch
    import transformers
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    _, ts_all = vr.frame_schedule(args.clip, args.every)
    wins = [(args.clip, ts_all[i:i + 8]) for i in range(0, len(ts_all), 8)][:args.windows]
    # transformers 경고를 모은다. 선형 어텐션이 PyTorch 대체 경로로 돌면 "falling back" 경고가 남는다.
    import logging
    warned = []

    class Grab(logging.Handler):
        def emit(self, rec):
            warned.append(rec.getMessage()[:300])

    logging.getLogger("transformers").addHandler(Grab(level=logging.WARNING))
    sampler = GpuSampler().start()
    sampler.phase = "load"
    proc, model, load_s = vr.load(args.model, "cuda")
    pkgs = {}
    for name in ("fla", "causal_conv1d", "kernels", "flash_attn"):
        try:
            pkgs[name] = getattr(__import__(name), "__version__", "있음")
        except Exception as e:
            pkgs[name] = f"없음 {type(e).__name__}"
    env = dict(model=vr.MODELS[args.model], revision=vr.REVISIONS[vr.MODELS[args.model]], gpu=torch.cuda.get_device_name(0),
               torch=torch.__version__, transformers=transformers.__version__, packages=pkgs,
               attn_implementation=getattr(model.config, "_attn_implementation", None), load_s=load_s, args=vars(args))
    (out_dir / "env.json").write_text(json.dumps(env, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("env", json.dumps(env, ensure_ascii=False), flush=True)

    sampler.phase = "warmup"
    gen(model, build_inputs(proc, model, [wins[0]], args.every), 32)
    torch.cuda.reset_peak_memory_stats()
    result = dict(env=env)
    result["b1"] = phase_b1(proc, model, wins, args, sampler)
    result["b1_peak_mib"] = round(torch.cuda.max_memory_allocated() / 2**20)
    result["profile"] = phase_profile(proc, model, wins[0], args, out_dir, sampler)
    result["batch"] = {}
    for k in [int(x) for x in args.batches.split(",") if x]:
        if k > len(wins):
            continue
        r, peak = phase_batch(proc, model, wins, k, args, sampler)
        result["batch"][str(k)] = dict(groups=r, peak_mib=peak)
    if args.static:
        result["static"] = phase_static(proc, model, wins, args, sampler)
    result["transformers_warnings"] = warned
    result["fallback_warned"] = any("falling back" in w for w in warned)
    sampler.phase = "end"
    time.sleep(0.3)
    sampler.stop()
    phases = ["load", "warmup", "b1", "profile"] + [f"batch_{k}" for k in result["batch"]] + (["static"] if args.static else [])
    result["gpu"] = {p: sampler.summary(p) for p in phases}
    (out_dir / "gpu_samples.tsv").write_text("t\tphase\tutil\tmem_mib\tpower_w\n" + "\n".join("\t".join(map(str, r)) for r in sampler.rows),
                                             encoding="utf-8", newline="\n")
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("gpu", json.dumps(result["gpu"]), flush=True)


if __name__ == "__main__":
    main()
