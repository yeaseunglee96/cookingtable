"""마디 4-23(S15P31E109-745): 731이 학습한 LoRA 어댑터를 Qwen3.5-27B 기본 가중치에 합쳐 bf16으로 저장한다.
합치기 부분은 731 pod/train27.py(origin/master ad9152f094) 96~105행과 같다: merge_and_unload → save_pretrained(5GB 조각) → processor 저장 →
기본 폴더의 설정 파일 가운데 합친 폴더에 없는 것(가중치 제외)을 복사. 다른 점: 학습 대신 저장된 어댑터를 PeftModel.from_pretrained로 읽는다.
python merge27.py --model <27B 폴더> --adapter <어댑터 폴더> --merged <합친 모델 폴더>
"""
import argparse, json, pathlib, shutil, time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--adapter", required=True); ap.add_argument("--merged", required=True)
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, AutoModelForImageTextToText
    from peft import PeftModel
    t0 = time.monotonic()
    proc = AutoProcessor.from_pretrained(a.model)
    base = AutoModelForImageTextToText.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda")
    model = PeftModel.from_pretrained(base, a.adapter)
    t1 = time.monotonic()
    model.eval()
    merged = model.merge_and_unload()
    md = pathlib.Path(a.merged); md.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(md, safe_serialization=True, max_shard_size="5GB")
    proc.save_pretrained(md)
    for x in pathlib.Path(a.model).iterdir():
        if x.is_file() and not x.name.endswith((".safetensors", ".bin")) and x.name != "model.safetensors.index.json" and not (md / x.name).exists():
            shutil.copy(x, md / x.name)
    print(json.dumps(dict(load_min=round((t1 - t0) / 60, 2), merge_save_min=round((time.monotonic() - t1) / 60, 2))), flush=True)


if __name__ == "__main__":
    main()
