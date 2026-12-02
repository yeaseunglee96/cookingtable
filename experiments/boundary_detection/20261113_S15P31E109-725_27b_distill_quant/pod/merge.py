"""마디 4-15의 덧붙임 파일(LoRA 어댑터)을 Qwen3.5-27B bf16에 합쳐 저장한다. 다시 학습하지 않는다.
4-15 train27.py의 합치기 부분과 같다(merge_and_unload → save_pretrained bf16, 기본 폴더의 설정 파일 복사).
python merge.py <27B 폴더> <어댑터 폴더> <저장 폴더>
"""
import json, pathlib, shutil, sys, time

import torch
from peft import PeftModel
from transformers import AutoModelForImageTextToText, AutoProcessor

base_dir, ad_dir, out = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
t0 = time.monotonic()
base = AutoModelForImageTextToText.from_pretrained(base_dir, torch_dtype=torch.bfloat16, device_map="cuda")
model = PeftModel.from_pretrained(base, ad_dir)
merged = model.merge_and_unload()
out.mkdir(parents=True, exist_ok=True)
merged.save_pretrained(out, safe_serialization=True, max_shard_size="5GB")
AutoProcessor.from_pretrained(base_dir).save_pretrained(out)
for x in pathlib.Path(base_dir).iterdir():
    if x.is_file() and not x.name.endswith((".safetensors", ".bin")) and x.name != "model.safetensors.index.json" and not (out / x.name).exists():
        shutil.copy(x, out / x.name)
print(json.dumps(dict(merge_min=round((time.monotonic() - t0) / 60, 2), peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2))), flush=True)
