"""2B가 사진 크기별로 쓰는 GPU 메모리를 이 PC(RTX 4050 6GB, transformers, bf16)에서 잰다. 채점에는 쓰지 않는다.

python measure_mem_local.py   → runs/qwen2b_local_mem/summary.json
크기마다 사진 10장(첫 영상의 앞 10구간)을 한 장씩 자유 답 지시문으로 읽히고, 최대 사용 메모리와 장당 시간을 적는다.
"""
import json, time
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor
from common import *

REV = "15852e8c16360a2fea060d615a32b45270f8a8fc"
OUT = HERE / "runs" / "qwen2b_local_mem"; OUT.mkdir(parents=True, exist_ok=True)
proc = AutoProcessor.from_pretrained("Qwen/Qwen3.5-2B", revision=REV)
model = AutoModelForImageTextToText.from_pretrained("Qwen/Qwen3.5-2B", revision=REV, dtype=torch.bfloat16, device_map={"": 0}).eval()
base = torch.cuda.memory_allocated() / 2**30
summ = dict(model="Qwen/Qwen3.5-2B", revision=REV, gpu=torch.cuda.get_device_name(0), engine="transformers bf16", loaded_gb=round(base, 2), sizes={})
J = jobs_free()[:10]
for w in sorted(WIDTHS):
    torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats(); ts = []; ntok = 0
    for k, j in enumerate([J[0]] + J):  # 첫 장은 준비용이라 시간에서 뺀다
        im = Image.open(FRAMES / str(w) / j["clip"] / f"{j['t']:05d}.jpg").convert("RGB")
        text = proc.apply_chat_template([{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": FREE}]}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        x = proc(text=[text], images=[im], return_tensors="pt").to(0)
        x["pixel_values"] = x["pixel_values"].to(torch.bfloat16)
        t1 = time.time()
        with torch.inference_mode():
            model.generate(**x, max_new_tokens=64, do_sample=False)
        if k:
            ts.append(time.time() - t1)
        ntok = int(x["input_ids"].shape[1])
    summ["sizes"][w] = dict(images=len(ts), in_tokens_per_image=ntok, peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2), s_per_image=round(sum(ts) / len(ts), 2))
    print(w, summ["sizes"][w], flush=True)
    (OUT / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
