"""2B 기본 모델(vLLM)이 긴 변 896픽셀 사진 1장과 영상별 목록으로 구간 재료를 고른다. Runpod Pod 안에서 실행.

python read_pick.py --out out/  입력: jobs.json(make_jobs.py가 만든 것), frames/896/<클립>/<초:05d>.jpg  출력: out/pick_896.jsonl, summary.json
앞 마디 read_vllm.py의 pick 갈래와 같은 설정(온도 0, 생각 끔, 최대 64토큰)이다.
"""
import argparse, json, pathlib, time
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B"); ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    J = json.loads((HERE / "jobs.json").read_text(encoding="utf-8"))
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    from vllm import LLM, SamplingParams
    import torch
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=8192, limit_mm_per_prompt={"image": 1}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32)
    summ = dict(model=a.model, revision=a.revision, gpu=torch.cuda.get_device_name(0), engine="vllm", load_s=round(time.monotonic() - t0, 1))
    jobs = J["jobs"]
    convs = [[{"role": "user", "content": [{"type": "image_pil", "image_pil": Image.open(HERE / "frames" / "896" / j["clip"] / f"{j['t']:05d}.jpg").convert("RGB")},
                                           {"type": "text", "text": J["PICK"].format(items=j["items"])}]}] for j in jobs]
    t1 = time.monotonic()
    res = llm.chat(convs, SamplingParams(temperature=0, max_tokens=64), chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    rows = [dict({k: j[k] for k in ("clip", "seg", "a", "b", "t")}, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids)) for j, r in zip(jobs, res)]
    (out / "pick_896.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    summ.update(calls=len(rows), wall_s=round(time.monotonic() - t1, 1), in_tokens=sum(r["in_tokens"] for r in rows), out_tokens=sum(r["out_tokens"] for r in rows))
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ), flush=True)


if __name__ == "__main__":
    main()
