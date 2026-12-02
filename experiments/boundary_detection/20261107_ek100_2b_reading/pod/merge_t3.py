"""5사이클: 3사이클 T3 ep2(435 ep2를 합친 기본 + 시각·언어 LoRA)를 다시 합쳐 전체 모델로 저장한다(3사이클 Pod의 합친 모델은 Pod와 함께 지워졌다).
python merge_t3.py --ep2 /root/ckpt_ep2 --t3 <train_t3/ckpt_ep2> --out <폴더>"""
import argparse
ap = argparse.ArgumentParser(); ap.add_argument("--ep2"); ap.add_argument("--t3"); ap.add_argument("--out")
ap.add_argument("--model", default="Qwen/Qwen3.5-2B"); ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
a = ap.parse_args()
import torch
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
from peft import PeftModel
base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
base = PeftModel.from_pretrained(base, a.ep2).merge_and_unload()
m = PeftModel.from_pretrained(base, a.t3).merge_and_unload()
m.save_pretrained(a.out, safe_serialization=True)
AutoProcessor.from_pretrained(a.model, revision=a.revision).save_pretrained(a.out)
print("saved", a.out)
