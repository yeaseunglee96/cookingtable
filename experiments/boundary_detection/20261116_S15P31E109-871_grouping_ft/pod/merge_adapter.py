"""run2: run1이 볼륨에 저장한 871 학습 어댑터(sha256 7225083b…)를 원본 27B bf16에 합친다. 학습은 하지 않는다.
793 recovery_merge.py와 같은 방법(어댑터 파일의 텐서 이름에서 대상 496개 층을 복원, r16·α32). run1이 볼륨 용량 초과로 평가 결과·FP8 사본을 잃어 다시 만드는 용도다.
python merge_adapter.py <어댑터 폴더> <원본 bf16> <출력>
"""
import hashlib, pathlib, shutil, sys
import torch
from safetensors import safe_open
from transformers import AutoModelForImageTextToText, AutoProcessor
from peft import LoraConfig, PeftModel

a, base, out = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3])
assert hashlib.file_digest((a / "adapter_model.safetensors").open("rb"), "sha256").hexdigest() == "7225083be2bab6b26467a182dd8a332dcff18745b8c3d631711032850891215e"
with safe_open(str(a / "adapter_model.safetensors"), framework="pt") as f:
    names = list(f.keys())
targets = [n.removeprefix("base_model.model.").removesuffix(".lora_A.weight") for n in names if n.endswith(".lora_A.weight")]
assert len(names) == 992 and len(targets) == 496
LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=targets, inference_mode=True, base_model_name_or_path=base).save_pretrained(a)
m = AutoModelForImageTextToText.from_pretrained(base, torch_dtype=torch.bfloat16, device_map="cuda")
m = PeftModel.from_pretrained(m, a, is_trainable=False); m.eval(); m = m.merge_and_unload()
out.mkdir(parents=True, exist_ok=True)
m.save_pretrained(out, safe_serialization=True, max_shard_size="5GB")
AutoProcessor.from_pretrained(base).save_pretrained(out)
for p in pathlib.Path(base).iterdir():
    if p.is_file() and not p.name.endswith((".safetensors", ".bin")) and p.name != "model.safetensors.index.json" and not (out / p.name).exists():
        shutil.copyfile(p, out / p.name)
print("합치기 완료", flush=True)
