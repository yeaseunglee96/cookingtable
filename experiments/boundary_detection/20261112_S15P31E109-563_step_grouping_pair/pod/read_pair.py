"""가지 (가): 학습 전 Qwen3.5-2B(vLLM)에 이웃 구간 대표 사진 2장(1280x720, 줄이지 않음)과 짝 지시문을 넣는다. Runpod 포드 안에서 실행.

python read_pair.py --model Qwen/Qwen3.5-2B --revision <판> --out out/
입력: jobs.json(prompt, jobs=[{clip, i, t1, t2}]), frames/<클립>/<초:03d>.jpg
출력: out/pair_2b.jsonl(짝마다 text·토큰 수), out/summary.json
"""
import argparse, json, pathlib, time
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--revision", default=""); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    J = json.loads((HERE / "jobs.json").read_text(encoding="utf-8"))
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    from vllm import LLM, SamplingParams
    import torch
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=(a.revision or None), max_model_len=8192, limit_mm_per_prompt={"image": 2}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32)
    summ = dict(model=a.model, revision=a.revision, gpu=torch.cuda.get_device_name(0), engine="vllm", load_s=round(time.monotonic() - t0, 1), temperature=0,
                enable_thinking=False, max_tokens=32, prompt_sha256=J["prompt_sha256"])

    def img(c, t):
        return Image.open(HERE / "frames" / c / f"{t:03d}.jpg").convert("RGB")

    jobs = J["jobs"]
    sizes = sorted({img(j["clip"], j["t1"]).size for j in jobs[:5]})
    convs = [[{"role": "user", "content": [{"type": "text", "text": "Photo 1"}, {"type": "image_pil", "image_pil": img(j["clip"], j["t1"])},
                                           {"type": "text", "text": "Photo 2"}, {"type": "image_pil", "image_pil": img(j["clip"], j["t2"])},
                                           {"type": "text", "text": J["prompt"]}]}] for j in jobs]
    t1 = time.monotonic()
    res = llm.chat(convs, SamplingParams(temperature=0, max_tokens=32), chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    wall = time.monotonic() - t1
    rows = [dict(j, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids)) for j, r in zip(jobs, res)]
    (out / "pair_2b.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    summ.update(calls=len(rows), wall_s=round(wall, 1), in_tokens=sum(r["in_tokens"] for r in rows), out_tokens=sum(r["out_tokens"] for r in rows), image_sizes=[list(s) for s in sizes])
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ), flush=True)


if __name__ == "__main__":
    main()
