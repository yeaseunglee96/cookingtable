"""2B(Qwen3.5-2B 기본)로 구간 대표 사진의 재료 이름을 읽는다. 이 PC GPU, transformers.

python read_2b_local.py   → runs/qwen2b/{free_448,free_896,free_1280,list,pick_448,pick_1280}.jsonl, summary.json
지시문·사진·구간은 common.py 그대로. 온도 0(greedy), 생각 끔.
"""
import json, time
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor
from common import *

REV = "15852e8c16360a2fea060d615a32b45270f8a8fc"
OUT = HERE / "runs" / "qwen2b"; OUT.mkdir(parents=True, exist_ok=True)
proc = AutoProcessor.from_pretrained("Qwen/Qwen3.5-2B", revision=REV)
model = AutoModelForImageTextToText.from_pretrained("Qwen/Qwen3.5-2B", revision=REV, dtype=torch.bfloat16, device_map={"": 0}).eval()
summ = dict(model="Qwen/Qwen3.5-2B", revision=REV, gpu=torch.cuda.get_device_name(0), engine="transformers", arms={})


@torch.inference_mode()
def ask(paths, prompt, max_new=64):
    images = [Image.open(p).convert("RGB") for p in paths]
    content = [{"type": "image", "image": i} for i in images] + [{"type": "text", "text": prompt}]
    text = proc.apply_chat_template([{"role": "user", "content": content}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    x = proc(text=[text], images=images, return_tensors="pt").to(0)
    x["pixel_values"] = x["pixel_values"].to(torch.bfloat16)
    y = model.generate(**x, max_new_tokens=max_new, do_sample=False)
    return proc.tokenizer.decode(y[0, x["input_ids"].shape[1]:], skip_special_tokens=True), int(x["input_ids"].shape[1])


def arm(name, jobs, fn):
    p = OUT / f"{name}.jsonl"
    done = {(r["clip"], r["seg"]) for r in map(json.loads, p.read_text(encoding="utf-8").splitlines())} if p.exists() else set()
    t0 = time.time(); n = tok = 0
    torch.cuda.reset_peak_memory_stats()
    with p.open("a", encoding="utf-8") as f:
        for j in jobs:
            if (j["clip"], j["seg"]) in done:
                continue
            t1 = time.time(); text, ntok = fn(j)
            f.write(json.dumps(dict(j, text=text, in_tokens=ntok, s=round(time.time() - t1, 2)), ensure_ascii=False) + "\n"); f.flush()
            n += 1; tok += ntok
    summ["arms"][name] = dict(calls=n, wall_s=round(time.time() - t0, 1), in_tokens=tok, peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2))
    print(name, summ["arms"][name], flush=True)
    (OUT / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


J = jobs_free()
for w in (448, 896, 1280):
    arm(f"free_{w}", J, lambda j, w=w: ask([FRAMES / str(w) / j["clip"] / f"{j['t']:05d}.jpg"], FREE))

arm("list", [dict(clip=c, seg=-1) for c in ALL],
    lambda j: ask([FRAMES / "448" / j["clip"] / f"{rep(a, b):05d}.jpg" for a, b in segments(j["clip"])], LIST.format(n=len(segments(j["clip"]))), 256))
items = {r["clip"]: parse_list(r["text"]) for r in map(json.loads, (OUT / "list.jsonl").read_text(encoding="utf-8").splitlines())}
for w in (448, 1280):
    arm(f"pick_{w}", J, lambda j, w=w: ask([FRAMES / str(w) / j["clip"] / f"{j['t']:05d}.jpg"], PICK.format(items=", ".join(items[j["clip"]]))))
