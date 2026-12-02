"""T6 서빙 적용 점검 (S15P31E109-494). vLLM에서 (lora) LoRA 요청으로, (merged) 합친 가중치로 같은 예제를 생성한다.

  python day8_gates/t6_vllm_apply.py --mode lora   --t6 day8_gates/runs/pod/t6
  python day8_gates/t6_vllm_apply.py --mode merged --t6 day8_gates/runs/pod/t6
"""
import argparse, json, pathlib, sys, time, traceback

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
from read_overlap_id import parse_id, conv  # noqa: E402

PROMPT = (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["lora", "merged"], required=True)
    ap.add_argument("--t6", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    a = ap.parse_args()
    T = pathlib.Path(a.t6)
    exs = json.loads((HERE / "t6_examples.json").read_text(encoding="utf-8"))["examples"]
    hf = {g["clip"]: g["text"] for g in json.loads((T / "t6_report.json").read_text(encoding="utf-8")).get("generate_reloaded", [])}
    rep = dict(mode=a.mode)
    try:
        from vllm import LLM, SamplingParams
        sp = SamplingParams(temperature=0, max_tokens=600)
        ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
        convs = [conv(PROMPT, ex["clip"], ex["ts"]) for ex in exs]
        t0 = time.monotonic()
        if a.mode == "lora":
            from vllm.lora.request import LoRARequest
            llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85,
                      seed=0, max_num_seqs=16, enable_lora=True, max_lora_rank=16, max_loras=1)
            rep["load_s"] = round(time.monotonic() - t0, 1)
            base = llm.chat(convs, sp, **ck)
            lo = llm.chat(convs, sp, lora_request=LoRARequest("t6", 1, str((T / "adapter").resolve())), **ck)
            pairs = [("base", base), ("lora", lo)]
        else:
            llm = LLM(model=str((T / "merged").resolve()), max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0, max_num_seqs=16)
            rep["load_s"] = round(time.monotonic() - t0, 1)
            pairs = [("merged", llm.chat(convs, sp, **ck))]
        for name, outs in pairs:
            rows = []
            for ex, o in zip(exs, outs):
                txt = o.outputs[0].text
                ok, r, _ = parse_id(txt, ex["ts"])
                same = sum((x["verb"], x["object"]) == (t["verb"], t["object"]) for x, t in zip(r, ex["target"]))
                rows.append(dict(clip=ex["clip"], ok=ok, frames_same_as_target=same, n=len(ex["ts"]), equals_hf_reloaded=(txt.strip() == hf.get(ex["clip"], "").strip()), text=txt))
            rep[name] = rows
        rep["ok"] = True
    except Exception as e:  # 지원 안 됨도 결과다
        rep["ok"] = False; rep["error"] = f"{type(e).__name__}: {e}"[:2000]; rep["trace"] = traceback.format_exc()[-4000:]
    (T / f"t6_vllm_{a.mode}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "trace"}, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main()
