"""Qwen(vLLM)으로 구간 대표 사진의 재료 이름을 읽는다. Runpod Pod 안에서 실행.

python read_vllm.py --model Qwen/Qwen3.5-27B --revision <판> --out out/
입력: jobs.json(구간·대표 초·지시문, 로컬 common.py에서 만든 것), frames/<폭>/<클립>/<초:05d>.jpg
출력: out/{free_448,free_1280,list,pick_448,pick_1280}.jsonl, summary.json  (형식은 read_2b_local.py와 같다)
"""
import argparse, json, pathlib, re, time
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--revision", default=""); ap.add_argument("--out", required=True)
    ap.add_argument("--free", default="448,1280"); ap.add_argument("--pick", default="448,1280"); ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--items", default="", help="다른 읽는 쪽이 만든 목록(json: 클립 -> 이름들). 주면 목록 만들기를 건너뛰고 pick<suffix>_<폭>만 돈다"); ap.add_argument("--suffix", default=""); ap.add_argument("--latency", type=int, default=0, help="자유 답을 한 장씩 차례로 N장 넣어 장당 시간을 잰다")
    a = ap.parse_args()
    J = json.loads((HERE / "jobs.json").read_text(encoding="utf-8"))
    FR = HERE / "frames"
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)

    from vllm import LLM, SamplingParams
    import torch
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=(a.revision or None), max_model_len=8192, limit_mm_per_prompt={"image": 25}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32, tensor_parallel_size=a.tp)
    summ = dict(model=a.model, revision=a.revision, gpu=torch.cuda.get_device_name(0), engine="vllm", load_s=round(time.monotonic() - t0, 1), arms={})


    def img(w, c, t):
        return Image.open(FR / str(w) / c / f"{t:05d}.jpg").convert("RGB")


    def run(name, jobs, convs, max_tokens):
        t1 = time.monotonic()
        res = llm.chat(convs, SamplingParams(temperature=0, max_tokens=max_tokens), chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
        wall = time.monotonic() - t1
        rows = [dict(j, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids)) for j, r in zip(jobs, res)]
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        summ["arms"][name] = dict(calls=len(rows), wall_s=round(wall, 1), in_tokens=sum(r["in_tokens"] for r in rows), out_tokens=sum(r["out_tokens"] for r in rows))
        print(name, json.dumps(summ["arms"][name]), flush=True)
        (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
        return rows


    def conv(images, text):
        return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in images] + [{"type": "text", "text": text}]}]


    def parse_list(text):
        o = []
        try:
            d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
            for k in ("ingredients", "tools"):
                for x in d.get(k) or []:
                    x = str(x).strip().lower()
                    if x and x not in o:
                        o.append(x)
        except Exception:
            pass
        return o


    jobs = J["jobs"]
    for w in [int(x) for x in a.free.split(",") if x]:
        run(f"free_{w}", jobs, [conv([img(w, j["clip"], j["t"])], J["FREE"]) for j in jobs], 64)
        if a.latency:
            ts = []
            for j in jobs[:a.latency]:
                t1 = time.monotonic()
                llm.chat([conv([img(w, j["clip"], j["t"])], J["FREE"])], SamplingParams(temperature=0, max_tokens=64), chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
                ts.append(time.monotonic() - t1)
            summ["arms"][f"free_{w}"]["seq_s_per_image"] = round(sum(ts) / len(ts), 3); summ["arms"][f"free_{w}"]["seq_n"] = len(ts)
            (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"free_{w} seq", summ["arms"][f"free_{w}"]["seq_s_per_image"], flush=True)
    if a.items:
        items = json.loads((HERE / a.items).read_text(encoding="utf-8"))
    else:
        lj = [dict(clip=c, seg=-1) for c in J["clips"]]
        rows = run("list", lj, [conv([img(448, c, t) for t in J["clips"][c]], J["LIST"].format(n=len(J["clips"][c]))) for c in J["clips"]], 256)
        items = {r["clip"]: parse_list(r["text"]) for r in rows}
    for w in [int(x) for x in a.pick.split(",") if x]:
        run(f"pick{a.suffix}_{w}", jobs, [conv([img(w, j["clip"], j["t"])], J["PICK"].format(items=", ".join(items[j["clip"]]))) for j in jobs], 64)


if __name__ == "__main__":
    main()
