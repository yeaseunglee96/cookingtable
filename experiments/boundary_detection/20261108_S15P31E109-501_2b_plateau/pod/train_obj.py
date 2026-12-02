"""501 학습기: 499 train_ek.py를 옮기고 세 가지를 더했다(나머지 입력·지시문·보류 마스킹·묶음 1×누적 8·스케줄은 같다).
 (1) --obj-weight W : 답 JSON의 "object" 값 글자에 걸친 토큰의 손실 가중치를 W로(나머지 1). 가중 평균으로 정규화.
 (2) --mc FILE      : 대상 고르기 보조 창(make_mc.py)을 주 창과 섞는다(창 단위 무작위 섞기). 지시문은 아래 MC_PROMPT.
 (3) --rank R       : R>16이면 --init 어댑터를 기본 가중치에 합친 뒤 언어 모델에 새 LoRA(r=R, α=2R)를 건다. 바퀴마다 합친 전체 모델 저장
                      (vLLM 판독은 합친 모델로, 499 read_ek.py는 LoRA 순위 16까지만 받음).

python train_obj.py --windows train_std.json [--mc train_mc.json] [--obj-weight 3] [--rank 128] --init /root/ckpt_ep2 --out out/a1 --epochs 2
"""
import argparse, json, os, pathlib, random, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "c435"))
import vlm_read as vr  # noqa: E402

PROMPT = (HERE / "c435" / "prompt_read.txt").read_text(encoding="utf-8")
PROMPT_CHG = (HERE / "prompt_read_chg.txt").read_text(encoding="utf-8") if (HERE / "prompt_read_chg.txt").exists() else ""   # 등록 E
MC_PROMPT = """You read frames from ONE home cooking video. The frames were taken every {EVERY} seconds and are in time order.
The attached images are in this order:
{LAYOUT}

For EVERY image, choose the main food or tool that the hands are acting on, from this list ONLY:
{OPTIONS}
Choose "none" if no hands or food work are in view.
Return ONLY this JSON, one row per image, in order:
{"frames": [{"id": number, "object": string}]}"""


def answer(rows):
    parts = [json.dumps(r, ensure_ascii=False) for r in rows]
    head = '{"frames": ['
    spans, objs, pos = [], [], len(head)
    for i, p in enumerate(parts):
        spans.append((pos, pos + len(p)))
        k = p.find('"object": ')
        if k >= 0:
            a = pos + k + len('"object": '); b = a + len(json.dumps(rows[i]["object"], ensure_ascii=False))
            objs.append((a, b))
        pos += len(p) + (2 if i < len(parts) - 1 else 0)
    return head + ", ".join(parts) + "]}", spans, objs


def build(proc, w, device, obj_w, width=448):
    imgs = [vr.frame(w["clip"], t, width) for t in w["ts"]]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(w["ts"]))
    tmpl = MC_PROMPT.replace("{OPTIONS}", ", ".join(json.dumps(o) for o in w["options"])) if w.get("kind") == "mc" else (PROMPT_CHG if w.get("kind") == "chg" else PROMPT)
    user = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": tmpl.replace("{LAYOUT}", lay).replace("{EVERY}", str(w.get("every", 3)))}]
    ans, spans, objs = answer(w["target"])
    kw = dict(tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
    p = proc.apply_chat_template([{"role": "user", "content": user}], add_generation_prompt=True, **kw)
    f = proc.apply_chat_template([{"role": "user", "content": user}, {"role": "assistant", "content": [{"type": "text", "text": ans}]}], add_generation_prompt=False, **kw)
    n = p["input_ids"].shape[1]
    labels = f["input_ids"].clone(); labels[:, :n] = -100
    import torch
    wt = torch.ones_like(labels, dtype=torch.float32)
    masked, fallback, n_obj = 0, False, 0
    if any(w["hold"]) or obj_w != 1.0:
        tok = proc.tokenizer(ans, add_special_tokens=False, return_offsets_mapping=True)
        ids = tok["input_ids"]
        if f["input_ids"][0, n:n + len(ids)].tolist() == ids:
            for j, (s, e) in enumerate(tok["offset_mapping"]):
                if obj_w != 1.0 and w.get("kind") != "mc" and any(s < b and e > a for a, b in objs):
                    wt[0, n + j] = obj_w; n_obj += 1
                for (a, b), h in zip(spans, w["hold"]):
                    if h and s < b and e > a:
                        labels[0, n + j] = -100; masked += 1
        else:
            fallback = True
    f = {k: v.to(device) for k, v in f.items()}
    return f, labels.to(device), wt.to(device), masked, fallback, n_obj


def wloss(logits, labels, wt):
    import torch.nn.functional as F
    lg = logits[:, :-1].float(); lb = labels[:, 1:]; w = wt[:, 1:]
    ce = F.cross_entropy(lg.reshape(-1, lg.shape[-1]), lb.reshape(-1), ignore_index=-100, reduction="none").view_as(lb)
    m = (lb != -100).float() * w
    return (ce * m).sum() / m.sum().clamp(min=1e-6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--windows", required=True)
    ap.add_argument("--mc", default="")
    ap.add_argument("--obj-weight", type=float, default=1.0)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--init", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--width", type=int, default=448, help="장면 가로 픽셀(등록 B)")
    ap.add_argument("--seed", type=int, default=0, help="등록 F: LoRA 초기화·창 순서 seed(0이면 이전과 같음)")
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import LoraConfig, PeftModel, get_peft_model
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    max_min = float(os.environ.get("MAX_TRAIN_MIN", "40"))
    W = json.loads((HERE / a.windows).read_text(encoding="utf-8"))["windows"]
    if a.mc:
        W = W + json.loads((HERE / a.mc).read_text(encoding="utf-8"))["windows"]
    torch.manual_seed(a.seed)
    proc = AutoProcessor.from_pretrained(a.model, revision=a.revision)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    merged = a.rank != 16
    if merged:
        if a.init:
            base = PeftModel.from_pretrained(base, a.init).merge_and_unload()
        cfg = LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                         target_modules=r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$")
        model = get_peft_model(base, cfg)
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
    rep = dict(seed=a.seed, width=a.width, windows_file=a.windows, mc_file=a.mc, obj_weight=a.obj_weight, rank=a.rank, merged_init=merged, init=a.init, windows=len(W), epochs=a.epochs,
               accum=a.accum, lr=a.lr, opt_steps_planned=total_opt, trainable_params=sum(p.numel() for p in params), log=[], epochs_done=0,
               masked_tokens=0, mask_fallback=0, obj_tokens=0, stopped_early=False)
    t0 = time.monotonic(); step = 0; run = []
    torch.cuda.reset_peak_memory_stats()
    for ep in range(a.epochs):
        order = list(range(len(W))); random.Random(ep + 1000 * a.seed).shuffle(order)
        for i, wi in enumerate(order):
            f, labels, wt, m, fb, no = build(proc, W[wi], "cuda", a.obj_weight, a.width)
            rep["max_tokens"] = max(rep.get("max_tokens", 0), int(f["input_ids"].shape[1]))
            if ep == 0:
                rep["masked_tokens"] += m; rep["mask_fallback"] += int(fb); rep["obj_tokens"] += no
            loss = wloss(model(**f).logits, labels, wt) / a.accum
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
        if merged:
            import copy
            m2 = copy.deepcopy(model).merge_and_unload(); m2.save_pretrained(out / f"merged_ep{ep + 1}", safe_serialization=True)
            proc.save_pretrained(out / f"merged_ep{ep + 1}"); del m2; torch.cuda.empty_cache()
        else:
            model.save_pretrained(out / f"ckpt_ep{ep + 1}")
        rep["epochs_done"] = ep + 1 if not rep["stopped_early"] else ep + 0.5
        rep["train_min"] = round((time.monotonic() - t0) / 60, 2); rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
        (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        if rep["stopped_early"]:
            break
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)


if __name__ == "__main__":
    main()
