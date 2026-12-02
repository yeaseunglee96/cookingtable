"""2B LoRA 추가 학습(추가 등록 8). 435 day9 train_lora.py를 옮기고 세 가지만 바꿨다:
 (1) 학습 창 파일을 인자로 받는다(--windows), (2) 435 ep2 어댑터에서 이어 학습한다(--init), (3) 바퀴마다 저장 이름에 갈래 이름을 붙인다.
입력·지시문·목표 형식·보류 마스킹·LoRA 설정(r16 α32 dropout 0.05, 언어 모델 q·k·v·o·gate·up·down)·묶음 1×누적 8은 같다.

python train_ek.py --windows train_ek_luna.json --init /root/ckpt_ep2 --out out/train_t1 --lr 5e-5 --epochs 2
"""
import argparse, json, os, pathlib, random, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "c435"))
import vlm_read as vr  # noqa: E402

PROMPT = (HERE / "c435" / "prompt_read.txt").read_text(encoding="utf-8")


def answer(rows):
    parts = [json.dumps(r, ensure_ascii=False) for r in rows]
    head = '{"frames": ['
    spans, pos = [], len(head)
    for i, p in enumerate(parts):
        spans.append((pos, pos + len(p))); pos += len(p) + (2 if i < len(parts) - 1 else 0)
    return head + ", ".join(parts) + "]}", spans


def build(proc, w, device):
    imgs = [vr.frame(w["clip"], t, 448) for t in w["ts"]]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(w["ts"]))
    user = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(w.get("every", 3)))}]
    ans, spans = answer(w["target"])
    kw = dict(tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
    p = proc.apply_chat_template([{"role": "user", "content": user}], add_generation_prompt=True, **kw)
    f = proc.apply_chat_template([{"role": "user", "content": user}, {"role": "assistant", "content": [{"type": "text", "text": ans}]}], add_generation_prompt=False, **kw)
    n = p["input_ids"].shape[1]
    labels = f["input_ids"].clone(); labels[:, :n] = -100
    masked, fallback = 0, False
    if any(w["hold"]):
        tok = proc.tokenizer(ans, add_special_tokens=False, return_offsets_mapping=True)
        ids = tok["input_ids"]
        if f["input_ids"][0, n:n + len(ids)].tolist() == ids:
            for (a, b), h in zip(spans, w["hold"]):
                if not h:
                    continue
                for j, (s, e) in enumerate(tok["offset_mapping"]):
                    if s < b and e > a:
                        labels[0, n + j] = -100; masked += 1
        else:
            fallback = True
    f = {k: v.to(device) for k, v in f.items()}; f["labels"] = labels.to(device)
    return f, masked, fallback


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--windows", required=True)
    ap.add_argument("--init", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--vision", action="store_true", help="--init 어댑터를 기본 가중치에 합친 뒤, 언어 모델 + 시각 인코더에 새 LoRA를 건다")
    ap.add_argument("--save-merged", action="store_true", help="바퀴마다 어댑터를 합친 전체 모델도 저장(vLLM은 시각 LoRA를 못 읽음)")
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import LoraConfig, PeftModel, get_peft_model
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    max_min = float(os.environ.get("MAX_TRAIN_MIN", "40"))
    W = json.loads((HERE / a.windows).read_text(encoding="utf-8"))["windows"]
    torch.manual_seed(0)
    proc = AutoProcessor.from_pretrained(a.model, revision=a.revision)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    if a.vision:
        if a.init:
            base = PeftModel.from_pretrained(base, a.init).merge_and_unload()
        cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                         target_modules=r".*(language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)|visual.*\.(qkv|proj|linear_fc1|linear_fc2))$")
        model = get_peft_model(base, cfg)
        rep_vis = sorted({n.split(".lora_A")[0].split(".")[-1] for n, _ in model.named_parameters() if "lora_A" in n and "visual" in n})
    elif a.init:
        model = PeftModel.from_pretrained(base, a.init, is_trainable=True)
    else:
        cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                         target_modules=r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$")
        model = get_peft_model(base, cfg)
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    total_opt = a.epochs * (len(W) // a.accum)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 20) * max(0.0, 1 - s / max(total_opt, 1)))
    rep = dict(vision=a.vision, vision_modules=locals().get("rep_vis", []), windows_file=a.windows, init=a.init, windows=len(W), epochs=a.epochs, accum=a.accum, lr=a.lr, opt_steps_planned=total_opt,
               trainable_params=sum(p.numel() for p in params), log=[], epochs_done=0, masked_tokens=0, mask_fallback=0, stopped_early=False)
    t0 = time.monotonic(); step = 0; run = []
    torch.cuda.reset_peak_memory_stats()
    for ep in range(a.epochs):
        order = list(range(len(W))); random.Random(ep).shuffle(order)
        for i, wi in enumerate(order):
            f, m, fb = build(proc, W[wi], "cuda")
            rep["max_tokens"] = max(rep.get("max_tokens", 0), int(f["input_ids"].shape[1]))
            if ep == 0:
                rep["masked_tokens"] += m; rep["mask_fallback"] += int(fb)
            loss = model(**f).loss / a.accum
            loss.backward(); run.append(float(loss) * a.accum)
            if (i + 1) % a.accum == 0:
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                opt.step(); sched.step(); opt.zero_grad(set_to_none=True); step += 1
                if step % 10 == 0:
                    rep["log"].append(dict(step=step, ep=ep, loss=round(sum(run) / len(run), 4), lr=sched.get_last_lr()[0],
                                           min=round((time.monotonic() - t0) / 60, 2)))
                    print(json.dumps(rep["log"][-1]), flush=True); run = []
                if (time.monotonic() - t0) / 60 > max_min:
                    rep["stopped_early"] = True
                    break
        model.save_pretrained(out / f"ckpt_ep{ep + 1}")
        if a.save_merged:
            import copy
            m2 = copy.deepcopy(model).merge_and_unload(); m2.save_pretrained(out / f"merged_ep{ep + 1}", safe_serialization=True)
            proc.save_pretrained(out / f"merged_ep{ep + 1}"); del m2; torch.cuda.empty_cache()
        rep["epochs_done"] = ep + 1 if not rep["stopped_early"] else ep + 0.5
        rep["train_min"] = round((time.monotonic() - t0) / 60, 2); rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
        (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        if rep["stopped_early"]:
            break
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)


if __name__ == "__main__":
    main()
