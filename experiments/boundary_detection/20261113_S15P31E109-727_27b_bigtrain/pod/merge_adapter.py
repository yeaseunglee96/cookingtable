"""포드 안: 이미 학습된 LoRA 어댑터(4-15)를 27B 기본 가중치에 bf16으로 합쳐 저장한다. 4-15 train27.py의 합치기 부분과 같은 방법.
python merge_adapter.py --model <27B 폴더> --adapter <어댑터 폴더> --merged <출력 폴더>
"""
import argparse, pathlib, shutil


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--model", required=True); ap.add_argument("--adapter", required=True); ap.add_argument("--merged", required=True)
    a = ap.parse_args()
    import torch
    from peft import PeftModel
    from transformers import AutoProcessor, AutoModelForImageTextToText
    base = AutoModelForImageTextToText.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda")
    merged = PeftModel.from_pretrained(base, a.adapter).merge_and_unload()
    md = pathlib.Path(a.merged); md.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(md, safe_serialization=True, max_shard_size="5GB")
    AutoProcessor.from_pretrained(a.model).save_pretrained(md)
    for x in pathlib.Path(a.model).iterdir():
        if x.is_file() and not x.name.endswith((".safetensors", ".bin")) and x.name != "model.safetensors.index.json" and not (md / x.name).exists():
            shutil.copy(x, md / x.name)
    print("merged", md, flush=True)


if __name__ == "__main__":
    main()
