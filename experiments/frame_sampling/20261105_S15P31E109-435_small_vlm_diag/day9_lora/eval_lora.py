"""LoRA 평가 판독 (S15P31E109-494). vLLM 한 엔진에서 기본 모델과 바퀴별 어댑터로 dev·final 클립을 연속 A로 읽는다.
연속 A = 원래 지시문, 8장 창을 24초씩 이어 붙임(day8 T3·T5와 같음). 원문 전부 저장.

  python day9_lora/eval_lora.py --train day9_lora/runs/pod/train --out day9_lora/runs/pod/eval
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
sys.path.insert(0, str(HERE.parent / "day8_gates"))
from read_overlap_id import conv  # noqa: E402
from read_gates import windows_cont, run  # noqa: E402

PROMPT = (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--train", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=128, enable_lora=True, max_lora_rank=16, max_loras=2)
    summ = dict(load_s=round(time.monotonic() - t0, 1), runs={})
    sp = SamplingParams(temperature=0, max_tokens=1024)
    targets = [("base", None)]
    for i, d in enumerate(sorted(pathlib.Path(a.train).glob("ckpt_ep*"))):
        targets.append((d.name, LoRARequest(d.name, i + 1, str(d.resolve()))))
    for split, mf in (("dev", HERE.parent / "day8_gates/frames_manifest_dev.json"), ("final", HERE / "frames_manifest_final.json")):
        man = json.loads(mf.read_text(encoding="utf-8"))["clips"]
        jobs = [dict(clip=v, offset=x, ts=ts) for v in man for x, ts in windows_cont(man[v]["seconds"], "A")]
        convs = [conv(PROMPT, j["clip"], j["ts"]) for j in jobs]
        for name, lr in targets:
            ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
            if lr is not None:
                ck["lora_request"] = lr
            res, s = run(llm, sp, ck, jobs, convs)
            s["video_s"] = sum(man[v]["seconds"] for v in man)
            (out / f"{split}_{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
            summ["runs"][f"{split}_{name}"] = s
            print(split, name, json.dumps(s), flush=True)
            (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
