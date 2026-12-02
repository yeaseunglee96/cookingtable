"""학습한 LoRA를 27B에 합쳐 vLLM이 읽을 전체 모델로 저장한다(빠른 설정의 속도를 바꾸지 않으려고 합친다).

python merge.py <27B 폴더> <어댑터 폴더> <출력 폴더>
가중치는 save_pretrained로 쓰고, 토크나이저·전처리·채팅 틀 등 가중치가 아닌 파일은 원래 27B 폴더의 것을 그대로 덮어 쓴다(config.json 제외).
"""
import pathlib, shutil, sys

import torch
from peft import PeftModel
from transformers import Qwen3_5ForConditionalGeneration

base_dir, ad, out = map(pathlib.Path, sys.argv[1:4])
m = Qwen3_5ForConditionalGeneration.from_pretrained(base_dir, torch_dtype=torch.bfloat16, device_map="cuda")
m = PeftModel.from_pretrained(m, ad).merge_and_unload()
m.save_pretrained(out, safe_serialization=True, max_shard_size="5GB")
for f in base_dir.iterdir():
    if f.is_file() and not f.name.endswith(".safetensors") and f.name not in ("config.json", "model.safetensors.index.json"):
        shutil.copy(f, out / f.name)
print("merged", out, flush=True)
