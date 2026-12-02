"""D22: read_yt2.py에 --width(장면 가로 픽셀, 기본 448)만 더했다. 원래 설명: Runpod 2차 묶음(D16): 2B 판독 지시문 두 판(orig / eat) x base·LoRA를 여러 클립 묶음에 읽는다. 435 판독 함수 그대로.

python read_yt2.py --manifest frames_manifest.json --arms arms.json --lora <ckpt_ep2> --out out/
arms.json: {"<arm>": {"model": "base"|"lora", "prompt": "orig"|"eat", "clips": [...]}}
지시문: prompt_read_orig.txt(435 prompt_read.txt와 같은 바이트), prompt_read_eat.txt(먹기 한 줄 추가).
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
C = HERE / "c435"
sys.path.insert(0, str(C)); sys.path.insert(0, str(C / "day2_quant")); sys.path.insert(0, str(C / "day7_overlap_id")); sys.path.insert(0, str(C / "day8_gates"))
import vlm_read as vr  # noqa: E402
from read_gates import windows_cont, run  # noqa: E402

PROMPTS = {k: (HERE / f"prompt_read_{k}.txt").read_text(encoding="utf-8") for k in ("orig", "eat", "neutral", "neutral_eat") if (HERE / f"prompt_read_{k}.txt").exists()}


def conv(prompt, v, ts, width=448):
    """c435 day7 read_overlap_id.conv와 같고, 장면 가로 픽셀만 인자로 받는다(원본은 448 고정)."""
    imgs = [vr.frame(v, t, width) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = prompt.replace("{LAYOUT}", lay).replace("{EVERY}", "3")
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--lora", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=448)
    ap.add_argument("--quant", default="", help="D24: fp8 = vLLM 동적 FP8")
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    import torch
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=12288, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=128, enable_lora=True, max_lora_rank=16, max_loras=2, **({"quantization": a.quant} if a.quant else {}))
    summ = dict(width=a.width, gpu=torch.cuda.get_device_name(0), load_s=round(time.monotonic() - t0, 1), runs={})
    sp = SamplingParams(temperature=0, max_tokens=1024)
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    arms = json.loads(pathlib.Path(a.arms).read_text(encoding="utf-8"))
    lr = LoRARequest("ep2", 1, str(pathlib.Path(a.lora).resolve()))
    for name, arm in arms.items():
        ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False, **({"lora_request": lr} if arm["model"] == "lora" else {}))
        jobs = [dict(clip=v, offset=x, ts=ts) for v in arm["clips"] for x, ts in windows_cont(man[v]["seconds"], "A")]
        convs = [conv(PROMPTS[arm["prompt"]], j["clip"], j["ts"], a.width) for j in jobs]
        res, s = run(llm, sp, ck, jobs, convs)
        s.update(video_s=sum(man[v]["seconds"] for v in arm["clips"]), model=arm["model"], prompt=arm["prompt"], clips=len(arm["clips"]))
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
        summ["runs"][name] = s
        print(name, json.dumps(s), flush=True)
        (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
