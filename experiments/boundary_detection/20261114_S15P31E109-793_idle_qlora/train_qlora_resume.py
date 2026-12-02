"""27B 4비트 LoRA의 한 걸음·중단·재개 파일럿. 운영 모델을 교체하지 않는다.

기존 4-22의 examples.json 형식을 읽는다. --limit 1 --max-steps 1부터 시험하고,
성공 전에는 Pod 조정기의 IDLE_TRAIN_ARGV_JSON에 넣지 않는다.
"""

import argparse
import json
import math
import os
import pathlib
import random
import re
import signal
import time

from checkpoint_store import acknowledge, digest_inputs, latest, publish


STOP = False


def request_stop(signum, frame):
    global STOP
    STOP = True


def next_position(epoch, index, count):
    return {"epoch": epoch + 1, "index": 0} if index + 1 == count else {"epoch": epoch, "index": index + 1}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("model", "data", "out", "checkpoint-ack"):
        ap.add_argument(f"--{name}", required=True)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--accum", type=int, default=1)
    ap.add_argument("--limit", type=int, default=1)
    ap.add_argument("--max-steps", type=int, default=1)
    ap.add_argument("--max-min", type=float, default=30)
    # 걸음 뒤 GPU 여유가 이 값보다 작으면 멈춘다. 2026-11-15 사용자 결정으로 운영 1회 학습은 1GiB를 쓴다
    # (학습과 서빙이 GPU를 동시에 쓰지 않아 학습 OOM은 학습만 끝낸다).
    ap.add_argument("--min-free-gib", type=float, default=2.0)
    args = ap.parse_args()
    if min(args.accum, args.limit, args.max_steps) < 1 or args.max_min <= 0:
        ap.error("accum, limit, max-steps, max-min은 양수여야 합니다")
    if "FP8" in args.model.upper():
        ap.error("4비트 파일럿에는 FP8 서빙 모델 대신 원본 27B가 필요합니다")

    import torch
    import torch.nn.functional as F
    import bitsandbytes as bnb
    from PIL import Image
    from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig

    data, out = pathlib.Path(args.data), pathlib.Path(args.out)
    raw = json.loads((data / "examples.json").read_text(encoding="utf-8"))
    examples = raw["examples"][:args.limit]
    epochs = raw["epochs"]
    if not examples or epochs < 1:
        raise ValueError("학습 예제와 바퀴 수가 필요합니다")
    config = {"model": args.model, "epochs": epochs, "lr": args.lr,
              "accum": args.accum,
              "quantization": "nf4-double-bf16", "lora": "r16-a32-dropout0.05"}
    fingerprint = digest_inputs(data, examples, config)
    resume = latest(out, fingerprint)
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    torch.manual_seed(0)
    torch.cuda.manual_seed_all(0)
    proc = AutoProcessor.from_pretrained(args.model)
    tok = proc.tokenizer
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                              bnb_4bit_compute_dtype=torch.bfloat16,
                              bnb_4bit_use_double_quant=True)
    base = AutoModelForImageTextToText.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, quantization_config=quant,
        device_map={"": 0})
    base = prepare_model_for_kbit_training(
        base, use_gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False})
    if resume:
        model = PeftModel.from_pretrained(base, resume[0] / "adapter", is_trainable=True)
    else:
        pat = re.compile(r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj|in_proj_qkvz|in_proj_ba|in_proj_qkv|in_proj_z|in_proj_b|in_proj_a|out_proj)$")
        targets = [name for name, module in base.named_modules()
                   if pat.match(name) and isinstance(module, bnb.nn.Linear4bit)]
        if not targets:
            raise ValueError("27B 언어 모델의 4비트 LoRA 대상 층을 찾지 못했습니다")
        model = get_peft_model(base, LoraConfig(
            r=16, lora_alpha=32, lora_dropout=0.05, target_modules=targets))
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    if not params:
        raise ValueError("학습할 LoRA 파라미터가 없습니다")
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.0)
    total = epochs * math.ceil(len(examples) / args.accum)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda step: min(1.0, (step + 1) / 10) * max(0.0, 1 - step / total))
    position = {"epoch": 0, "index": 0}
    step = 0
    if resume:
        state = torch.load(resume[0] / "state.pt", map_location="cpu", weights_only=True)
        opt.load_state_dict(state["optimizer"])
        sched.load_state_dict(state["scheduler"])
        torch.set_rng_state(state["torch_rng"])
        torch.cuda.set_rng_state(state["cuda_rng"])
        position = state["position"]
        step = state["step"]
        if position != resume[1]["position"] or step != resume[1]["step"]:
            raise ValueError("체크포인트 포인터와 학습 상태가 다릅니다")
    if step >= args.max_steps or position["epoch"] >= epochs:
        print(json.dumps({"state": "already_complete", "step": step}), flush=True)
        return

    core = model.base_model.model
    inner, head = core.model, core.lm_head
    end_ids = tok("<|im_end|>", add_special_tokens=False)["input_ids"]

    def save(position_now):
        def save_state(path):
            torch.save({"optimizer": opt.state_dict(), "scheduler": sched.state_dict(),
                        "position": position_now, "step": step,
                        "torch_rng": torch.get_rng_state(),
                        "cuda_rng": torch.cuda.get_rng_state()}, path)

        return publish(out, args.checkpoint_ack, fingerprint, step, position_now,
                       model.save_pretrained, save_state)

    if not resume:
        save(position)
    if STOP:
        if resume:
            acknowledge(args.checkpoint_ack, resume[1])
        return

    def build(example):
        images = [Image.open(data / path).convert("RGB") for path in example["sheets"]]
        message = [{"role": "user", "content":
                    [{"type": "image", "image": im} for im in images] +
                    [{"type": "text", "text": example["prompt"]}]}]
        prompt = proc.apply_chat_template(message, add_generation_prompt=True,
                                          tokenize=True, return_dict=True,
                                          return_tensors="pt", enable_thinking=False)
        answer = tok(example["target"], add_special_tokens=False)["input_ids"] + end_ids
        prefix = prompt["input_ids"].shape[1]
        batch = dict(prompt)
        batch["input_ids"] = torch.cat([prompt["input_ids"], torch.tensor([answer])], dim=1)
        batch["attention_mask"] = torch.ones_like(batch["input_ids"])
        if "mm_token_type_ids" in batch:
            batch["mm_token_type_ids"] = torch.cat([
                prompt["mm_token_type_ids"],
                torch.zeros((1, len(answer)), dtype=prompt["mm_token_type_ids"].dtype)], dim=1)
        return {key: value.to("cuda") if hasattr(value, "to") else value
                for key, value in batch.items()}, prefix

    started = time.monotonic()
    torch.cuda.reset_peak_memory_stats()
    for epoch in range(position["epoch"], epochs):
        order = list(range(len(examples)))
        random.Random(epoch).shuffle(order)
        begin = position["index"] if epoch == position["epoch"] else 0
        for index in range(begin, len(order)):
            batch, prefix = build(examples[order[index]])
            length = batch["input_ids"].shape[1]
            hidden = inner(**batch).last_hidden_state[:, prefix - 1:length - 1]
            logits = head(hidden).float()
            loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                                   batch["input_ids"][:, prefix:].reshape(-1)) / args.accum
            loss.backward()
            del hidden, logits, loss, batch
            boundary = (index + 1) % args.accum == 0 or index + 1 == len(order)
            if STOP and not boundary:
                opt.zero_grad(set_to_none=True)
                current = latest(out, fingerprint)
                acknowledge(args.checkpoint_ack, current[1])
                print(json.dumps({"state": "interrupted_before_step", "step": step}), flush=True)
                return
            if not boundary:
                continue
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            step += 1
            position = next_position(epoch, index, len(order))
            saved = save(position)
            free, total_bytes = torch.cuda.mem_get_info()
            print(json.dumps({"step": step, "checkpoint": str(saved),
                              "peak_reserved_gib": round(torch.cuda.max_memory_reserved() / 2**30, 2),
                              "free_gib": round(free / 2**30, 2),
                              "total_gib": round(total_bytes / 2**30, 2),
                              "elapsed_s": round(time.monotonic() - started, 1)}), flush=True)
            if free < args.min_free_gib * 2**30:
                raise RuntimeError(f"학습 뒤 GPU 여유 메모리가 {args.min_free_gib}GiB 미만입니다")
            if STOP or step >= args.max_steps or (time.monotonic() - started) / 60 >= args.max_min:
                return


if __name__ == "__main__":
    main()
