"""마디 1-다-3: 1-다-1 가지 A 어댑터(ckpt_ep2)를 기본 2B에 합쳐 vLLM이 읽을 수 있는 전체 모델로 저장한다.
1-다-1의 train_ek.py가 merged_ep2를 만든 방식(PeftModel → merge_and_unload → save_pretrained, bf16)과 같다.

python merge_adapter.py --adapter /workspace/s15p31e109-564-lora/out/train_A/ckpt_ep2 --out merged_ga
"""
import argparse, json, pathlib

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
ap.add_argument("--adapter", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
import torch
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
from peft import PeftModel

proc = AutoProcessor.from_pretrained(a.model, revision=a.revision)
base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
m = PeftModel.from_pretrained(base, a.adapter)
n_lora = sum(1 for n, _ in m.named_parameters() if "lora_A" in n)
n_vis = sum(1 for n, _ in m.named_parameters() if "lora_A" in n and "visual" in n)
m = m.merge_and_unload()
out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
m.save_pretrained(out, safe_serialization=True); proc.save_pretrained(out)
rep = dict(adapter=a.adapter, lora_modules=n_lora, lora_visual_modules=n_vis, adapter_config=json.loads((pathlib.Path(a.adapter) / "adapter_config.json").read_text()))
(out / "merge_report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in rep.items() if k != "adapter_config"}), flush=True)
