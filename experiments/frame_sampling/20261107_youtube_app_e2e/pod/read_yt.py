"""Runpod 2B 판독 (478 계획 경로) — 무작위 YouTube 클립. 435의 판독 함수를 그대로 쓴다(지시문 prompt_read.txt, 8장 창을 24초씩).

python read_yt.py --manifest frames_manifest.json --lora <ckpt_ep2> --out out/
- base(Qwen3.5-2B BF16)와 LoRA(494 ckpt_ep2)를 한 vLLM 엔진에서 읽는다(eval_lora.py와 같은 엔진 설정).
- 묶음 처리 시간(전체 클립 한 번에)과, 앱처럼 영상 한 편씩 보낼 때의 지연(클립별 따로 llm.chat)을 둘 다 잰다.
- 원문 전부 저장. 모델 호출 수·토큰·시간은 summary.json.
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
C = HERE / "c435"   # 435 코드 사본(같은 바이트, start.sh가 볼륨에서 복사)
sys.path.insert(0, str(C)); sys.path.insert(0, str(C / "day2_quant")); sys.path.insert(0, str(C / "day7_overlap_id")); sys.path.insert(0, str(C / "day8_gates"))
from read_overlap_id import conv  # noqa: E402
from read_gates import windows_cont, run  # noqa: E402

PROMPT = (C / "prompt_read.txt").read_text(encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--lora", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    import torch
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=128, enable_lora=True, max_lora_rank=16, max_loras=2)
    summ = dict(gpu=torch.cuda.get_device_name(0), load_s=round(time.monotonic() - t0, 1), runs={}, per_clip={})
    sp = SamplingParams(temperature=0, max_tokens=1024)
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    targets = [("base", None), ("lora", LoRARequest("ep2", 1, str(pathlib.Path(a.lora).resolve())))]
    jobs = [dict(clip=v, offset=x, ts=ts) for v in man for x, ts in windows_cont(man[v]["seconds"], "A")]
    convs = [conv(PROMPT, j["clip"], j["ts"]) for j in jobs]
    # warm-up: one window each, so compile/first-call time is not charged to a clip
    for name, lr in targets:
        ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False, **({"lora_request": lr} if lr else {}))
        t = time.monotonic(); llm.chat(convs[:1], sp, **ck); summ[f"warmup_{name}_s"] = round(time.monotonic() - t, 2)
    for name, lr in targets:
        ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False, **({"lora_request": lr} if lr else {}))
        # 1) the whole batch at once (throughput)
        res, s = run(llm, sp, ck, jobs, convs)
        s["video_s"] = sum(man[v]["seconds"] for v in man)
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
        summ["runs"][name] = s
        # 2) one video at a time, as the app would send it (latency per video)
        for v in man:
            idx = [i for i, j in enumerate(jobs) if j["clip"] == v]
            _, s2 = run(llm, sp, ck, [jobs[i] for i in idx], [convs[i] for i in idx])
            summ["per_clip"].setdefault(name, {})[v] = dict(seconds=man[v]["seconds"], windows=len(idx), **s2)
        print(name, json.dumps(s), flush=True)
        (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
