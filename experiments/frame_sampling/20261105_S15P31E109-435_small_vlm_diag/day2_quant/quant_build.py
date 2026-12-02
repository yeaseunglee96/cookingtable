"""2B·0.8B 양자화본을 만든다 (S15P31E109-435 2일차, preregistration.md 3절).

  python day2_quant/quant_build.py --model 2B --scheme fp8 --out /root/q/2b-fp8
  python day2_quant/quant_build.py --model 2B --scheme w4a16 --out /root/q/2b-w4a16   (보정: calib_windows.json)

비전 인코더·lm_head·임베딩·선형 어텐션 conv1d·in_proj_a·in_proj_b는 BF16으로 남긴다(공식 27B 양자화본과 같은 제외 목록).
FRAMES_DIR은 보정 프레임 폴더를 가리켜야 한다(w4a16만).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import vlm_read as vr  # noqa: E402

IGNORE = ["lm_head", "re:.*visual.*", "re:.*embed_tokens", "re:.*linear_attn\\.conv1d", "re:.*linear_attn\\.in_proj_a",
          "re:.*linear_attn\\.in_proj_b", "re:.*mtp.*"]


def calib_samples(proc):
    wins = json.loads((HERE / "calib_windows.json").read_text(encoding="utf-8"))["windows"]
    out = []
    for w in wins:
        imgs = [vr.frame(w["clip"], t, 448) for t in w["ts"]]
        lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(w["ts"]))
        text = vr.PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", "3")
        msgs = [{"role": "user", "content": [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": text}]}]
        x = proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
                                     enable_thinking=False)
        out.append({k: v.tolist() for k, v in x.items()})  # input_ids 등은 (1, L) 배치 차원을 그대로 둔다
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=["0.8B", "2B"])
    ap.add_argument("--scheme", required=True, choices=["fp8", "w4a16"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    import torch
    import transformers
    import llmcompressor
    from llmcompressor import oneshot
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    repo = vr.MODELS[args.model]
    rec = dict(model=repo, revision=vr.REVISIONS[repo], scheme=args.scheme, ignore=IGNORE, llmcompressor=llmcompressor.__version__,
               transformers=transformers.__version__, torch=torch.__version__)
    t0 = time.monotonic()
    from huggingface_hub import snapshot_download
    # 허브 이름으로 부르면 오프라인에서 없는 선택 파일을 찾다 실패한다(2차 실행). 고정 리비전의 로컬 스냅샷 경로로 부른다.
    src = snapshot_download(repo, revision=vr.REVISIONS[repo], local_files_only=True)
    rec["source_path"] = src
    proc = AutoProcessor.from_pretrained(src)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(src, dtype=torch.bfloat16, device_map="cuda")
    if args.scheme == "fp8":
        from llmcompressor.modifiers.quantization import QuantizationModifier
        oneshot(model=model, recipe=QuantizationModifier(targets="Linear", scheme="FP8_DYNAMIC", ignore=IGNORE))
    else:
        from datasets import Dataset
        from llmcompressor.modifiers.quantization import GPTQModifier
        ds = Dataset.from_list(calib_samples(proc))
        rec["calib_windows"] = len(ds)

        def collate(batch):
            assert len(batch) == 1
            return {k: torch.tensor(v) for k, v in batch[0].items()}

        recipe = GPTQModifier(targets="Linear", scheme="W4A16", ignore=IGNORE)
        tries = [dict(sequential_targets=["Qwen3_5DecoderLayer"]), dict(pipeline="basic")]
        for i, extra in enumerate(tries):  # 순차 처리가 안 되면 한 번에 처리로 바꾼다(실패도 기록)
            try:
                oneshot(model=model, dataset=ds, recipe=recipe, num_calibration_samples=len(ds), max_seq_length=2048,
                        data_collator=collate, **extra)
                rec["pipeline"] = extra
                break
            except Exception as e:
                rec[f"try{i}_error"] = f"{type(e).__name__}: {str(e)[:400]}"
                print("GPTQ 시도 실패", extra, rec[f"try{i}_error"], flush=True)
                if i == len(tries) - 1:
                    raise
                model = Qwen3_5ForConditionalGeneration.from_pretrained(src, dtype=torch.bfloat16, device_map="cuda")
    out = pathlib.Path(args.out)
    model.save_pretrained(out, save_compressed=True)
    proc.save_pretrained(out)
    rec["build_s"] = round(time.monotonic() - t0, 1)
    rec["files"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.safetensors"))}
    rec["size_gb"] = round(sum(p.stat().st_size for p in out.iterdir()) / 1e9, 2)
    # 실제로 줄어든 층과 남은 층을 센다
    cfg = json.loads((out / "config.json").read_text(encoding="utf-8")).get("quantization_config", {})
    rec["quantization_config_keys"] = sorted(cfg)
    (out / "build_record.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print("build", json.dumps(rec, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
