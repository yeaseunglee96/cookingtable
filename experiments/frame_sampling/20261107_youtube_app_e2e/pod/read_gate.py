"""D25: 앱 요리 관문을 2B로. Sonnet 관문과 같은 판(영상당 12장 4x3) 한 장과 같은 지시문(gate_prompt.txt)을 base·435 ep2로 읽는다.

python read_gate.py --sheets <폴더/<id>.jpg> --prompt gate_prompt.txt --lora <ckpt> --out out/gate
결과: out/gate/gate_<arm>.jsonl (id, text, kind), summary.json(시간)
"""
import argparse, json, pathlib, re, time


def kind(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)).get("kind") if m else None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--sheets", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--lora", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from PIL import Image
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=8192, limit_mm_per_prompt={"image": 1}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=64, enable_lora=True, max_lora_rank=16, max_loras=2)
    load = time.monotonic() - t0
    prompt = pathlib.Path(a.prompt).read_text(encoding="utf-8")
    files = sorted(pathlib.Path(a.sheets).glob("*.jpg"))
    convs = [[{"role": "user", "content": [{"type": "image_pil", "image_pil": Image.open(f).convert("RGB")}, {"type": "text", "text": prompt}]}] for f in files]
    sp = SamplingParams(temperature=0, max_tokens=80)
    summ = dict(load_s=round(load, 1), n=len(files), arms={})
    for arm, lr in (("base", None), ("lora", LoRARequest("ep2", 1, str(pathlib.Path(a.lora).resolve())))):
        t1 = time.monotonic()
        res = llm.chat(convs, sp, chat_template_kwargs={"enable_thinking": False}, use_tqdm=False, **({"lora_request": lr} if lr else {}))
        rows = [dict(id=f.stem, text=o.outputs[0].text, kind=kind(o.outputs[0].text)) for f, o in zip(files, res)]
        (out / f"gate_{arm}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        summ["arms"][arm] = dict(gen_s=round(time.monotonic() - t1, 1), unparsed=sum(r["kind"] is None for r in rows))
        (out / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
        print(arm, summ["arms"][arm], flush=True)


if __name__ == "__main__":
    main()
