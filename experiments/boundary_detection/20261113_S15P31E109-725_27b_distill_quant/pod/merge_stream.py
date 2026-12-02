"""4-15 덧붙임 파일(LoRA)을 27B bf16 무게 파일에 CPU에서 하나씩 합친다(GPU·큰 메모리 불필요). 05:30 고침: A100 재고가 없어 merge.py 대신 씀.

peft merge와 같은 식: W ← W + (lora_alpha / r) · (B @ A). 계산은 float32, 저장은 원래 dtype(bf16).
덧붙임 키 'base_model.model.<이름>.lora_A.weight' ↔ 기본 키 '<이름>.weight'. 기본 무게 파일(11개)을 차례로 읽어 고친 뒤 같은 이름으로 저장하고,
무게 아닌 파일(설정·처리기·색인)은 그대로 복사한다. 합친 키 수가 덧붙임 대상 수(496)와 다르면 실패로 끝낸다.
python merge_stream.py <27B 폴더> <어댑터 폴더> <저장 폴더>
"""
import json, pathlib, shutil, sys, time

import torch
from safetensors.torch import load_file, save_file

base, ad, out = map(pathlib.Path, sys.argv[1:4])
t0 = time.monotonic()
cfg = json.loads((ad / "adapter_config.json").read_text())
assert not cfg.get("use_rslora") and not cfg.get("use_dora")
scale = cfg["lora_alpha"] / cfg["r"]
A = load_file(str(ad / "adapter_model.safetensors"))
pairs = {}
for k in A:
    if k.endswith(".lora_A.weight"):
        name = k[len("base_model.model."):-len(".lora_A.weight")] + ".weight"
        pairs[name] = (A[k], A[k.replace(".lora_A.", ".lora_B.")])
out.mkdir(parents=True, exist_ok=True)
idx = json.loads((base / "model.safetensors.index.json").read_text())
done = 0
for shard in sorted(set(idx["weight_map"].values())):
    t = load_file(str(base / shard))
    for name in list(t):
        if name in pairs:
            a, b = pairs[name]
            w = t[name]
            t[name] = (w.float() + scale * (b.float() @ a.float())).to(w.dtype).contiguous()
            done += 1
    save_file(t, str(out / shard), metadata={"format": "pt"})
    print(shard, len(t), done, f"{time.monotonic() - t0:.0f}s", flush=True)
    del t
for x in base.iterdir():
    if x.is_file() and not x.name.endswith(".safetensors"):
        shutil.copy(x, out / x.name)
assert done == len(pairs), (done, len(pairs))
print(json.dumps(dict(merged_tensors=done, scale=scale, merge_min=round((time.monotonic() - t0) / 60, 2))), flush=True)
