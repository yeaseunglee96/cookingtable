"""마디 1-카: 1-잠-1의 read_ek.py(볼륨 s15p31e109-564-locked/code/read_ek.py)에서 창을 한꺼번에 보내던 run() 호출만 하나씩 보내기로 바꾼 판. 그 밖은 그대로.
원래 설명: EK100 사람 정답 영상을 2B(base / 435 S3 LoRA ep2)로 판독한다. 435 판독 함수(지시문·파서·재시도) 그대로, 장면 간격만 갈래별.

python read_ek.py --manifest ek_manifest.json --arms arms.json --lora <ckpt_ep2> --out out/
ek_manifest.json: {"clips": {"<vid>": {"seconds": n}}}  장면: $FRAMES_DIR/<vid>/<t:05d>.jpg (1fps, 448px)
arms.json: {"<arm>": {"model": "base"|"lora", "every": 1|3}}
창: 간격 every로 고른 초를 8장씩 겹침 없이 잇는다(435 A_cont와 같은 모양). 지시문의 {EVERY}에 간격을 넣는다.
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
C = HERE / "c435"
sys.path.insert(0, str(C)); sys.path.insert(0, str(C / "day2_quant")); sys.path.insert(0, str(C / "day7_overlap_id")); sys.path.insert(0, str(C / "day8_gates"))
import vlm_read as vr  # noqa: E402
from read_gates import run  # noqa: E402

PROMPT = (C / "prompt_read.txt").read_text(encoding="utf-8")


def windows(seconds, every):
    ts = list(range(0, seconds, every))
    return [(i, ts[i:i + 8]) for i in range(0, len(ts), 8)]


def conv(v, ts, every):
    imgs = [vr.frame(v, t, 448) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(every))
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--lora", default="")
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--quant", default="", help="fp8 = vLLM 동적 FP8(478 서빙 설정)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    import torch
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=(a.revision or None), max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=128, tensor_parallel_size=a.tp, **({'quantization': a.quant} if a.quant else {}), **(dict(enable_lora=True, max_lora_rank=16, max_loras=2) if a.lora else {}))
    summ = dict(model_id=a.model, revision=a.revision, quant=a.quant or "bf16", gpu=torch.cuda.get_device_name(0), load_s=round(time.monotonic() - t0, 1), runs={})
    sp = SamplingParams(temperature=0, max_tokens=1024)
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    arms = json.loads(pathlib.Path(a.arms).read_text(encoding="utf-8"))
    lr = LoRARequest("ep2", 1, str(pathlib.Path(a.lora).resolve())) if a.lora else None
    for name, arm in arms.items():
        ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False, **({"lora_request": lr} if arm["model"] == "lora" else {}))
        jobs = [dict(clip=v, offset=x, ts=ts) for v in man for x, ts in windows(man[v]["seconds"], arm["every"])]
        t1 = time.monotonic(); convs = [conv(j["clip"], j["ts"], arm["every"]) for j in jobs]; prep = time.monotonic() - t1
        # 1-카: 창을 하나씩 차례로 보낸다(동시 요청 1). run()은 창 하나로 부르고, 실패 재시도도 그 창 안에서 한다.
        res, s = [], dict(calls=0, first_pass_s=0.0, retry_s=0.0, failed_first=0, failed_final=0, id_shift=0)
        t2 = time.monotonic()
        for k, (jj, cc) in enumerate(zip(jobs, convs)):
            r1, s1 = run(llm, sp, ck, [jj], [cc]); res += r1
            for key in s:
                s[key] = round(s[key] + s1[key], 2) if isinstance(s[key], float) else s[key] + s1[key]
            if k % 50 == 0:
                print(name, k, len(jobs), round(time.monotonic() - t2, 1), flush=True)
        s["sequential"] = True; s["wall_s"] = round(time.monotonic() - t2, 1)
        s.update(video_s=sum(man[v]["seconds"] for v in man), frames=sum(len(j["ts"]) for j in jobs), image_prep_s=round(prep, 2),
                 model=arm["model"], every=arm["every"], clips=len(man))
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
        summ["runs"][name] = s
        print(name, json.dumps(s), flush=True)
        (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
