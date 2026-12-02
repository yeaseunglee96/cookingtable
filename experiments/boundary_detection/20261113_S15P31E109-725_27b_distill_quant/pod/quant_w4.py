"""(나) 합친 27B를 4비트(W4A16: 가중치 4비트 정수, 128개씩 묶음 대칭, 계산은 16비트)로 양자화한다. 보정 자료 없이 최솟값·최댓값으로 정하는 방식(RTN).
llm-compressor 0.15.0 QuantizationModifier(scheme="W4A16"). 빼는 층은 공개 4비트 판(cyankiwi/Qwen3.5-27B-AWQ-4bit)과 같다:
lm_head, 사진 인코더 전체, 선형 주의층의 in_proj_a·in_proj_b(출력 48개라 묶음 계산에 맞지 않음), mtp.
python quant_w4.py <합친 폴더> <저장 폴더>
"""
import json, os, pathlib, shutil, sys, time

import torch
from transformers import AutoModelForImageTextToText
from llmcompressor import oneshot
from llmcompressor.modifiers.quantization import QuantizationModifier

src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
t0 = time.monotonic()
# 05:30 고침: 48GB급 GPU에서는 bf16 27B(약 54GB)가 다 들어가지 않으므로 GPU에 GPU_GIB만큼 두고 나머지는 CPU 메모리에 둔다(보정 자료 없는 방식이라 가능)
mm = {0: os.environ.get("GPU_GIB", "40") + "GiB", "cpu": os.environ.get("CPU_GIB", "100") + "GiB"}
model = AutoModelForImageTextToText.from_pretrained(src, torch_dtype=torch.bfloat16, device_map="auto", max_memory=mm)
recipe = QuantizationModifier(targets="Linear", scheme="W4A16",
                              ignore=["lm_head", "re:.*visual.*", "re:.*linear_attn\\.in_proj_a$", "re:.*linear_attn\\.in_proj_b$", "re:.*mtp.*"])
oneshot(model=model, recipe=recipe)
out.mkdir(parents=True, exist_ok=True)
model.save_pretrained(out, save_compressed=True)
# 05:47 고침: 처리기를 불러 저장하면 torchvision이 필요해 실패했다. 합친 폴더의 처리기·토크나이저 파일을 그대로 복사한다.
for x in src.iterdir():
    if x.is_file() and not x.name.endswith((".safetensors", ".bin")) and x.name not in ("model.safetensors.index.json", "config.json") and not (out / x.name).exists():
        shutil.copy(x, out / x.name)
print(json.dumps(dict(quant_min=round((time.monotonic() - t0) / 60, 2), peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2),
                      size_gb=round(sum(f.stat().st_size for f in out.glob("*.safetensors")) / 2**30, 2))), flush=True)
