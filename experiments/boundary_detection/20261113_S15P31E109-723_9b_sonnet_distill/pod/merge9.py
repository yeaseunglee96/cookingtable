"""마디 4-16: 학습 포드가 만든 LoRA 어댑터를 Qwen3.5-9B에 합쳐 bf16으로 저장한다(train27.py 끝의 합치기와 같은 방법).
python merge9.py --model <9B 폴더> --adapter <어댑터 폴더> --merged <저장 폴더>
"""
import argparse, json, pathlib, shutil, time


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--model", required=True); ap.add_argument("--adapter", required=True); ap.add_argument("--merged", required=True)
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, AutoModelForImageTextToText
    from peft import PeftModel
    t0 = time.monotonic()
    base = AutoModelForImageTextToText.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda")
    merged = PeftModel.from_pretrained(base, a.adapter).merge_and_unload()
    md = pathlib.Path(a.merged); md.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(md, safe_serialization=True, max_shard_size="5GB")
    AutoProcessor.from_pretrained(a.model).save_pretrained(md)
    for x in pathlib.Path(a.model).iterdir():   # train27.py와 같이: 기본 폴더의 설정 파일 가운데 합친 폴더에 없는 것(가중치 제외)
        if x.is_file() and not x.name.endswith((".safetensors", ".bin")) and x.name != "model.safetensors.index.json" and not (md / x.name).exists():
            shutil.copy(x, md / x.name)
    print(json.dumps(dict(merge_save_min=round((time.monotonic() - t0) / 60, 2))), flush=True)


if __name__ == "__main__":
    main()
