"""2B 판독 소형 LoRA 증류 1회 (S15P31E109-494, preregistration.md).

학생 입력: 원래 지시문(../prompt_read.txt) + 3초 8장. 목표: train_windows.json의 교사 행(압축 JSON).
보류 사진의 행은 손실에서 뺀다(토큰 위치를 글자 위치로 찾아 -100).
LoRA r 16, α 32, dropout 0.05, 언어 모델 q·k·v·o·gate·up·down. AdamW lr 1e-4, 앞 20 최적화 걸음 워밍업 뒤 선형 감소,
묶음 1 × 누적 8, 2바퀴, 순서 seed 0. 바퀴마다 어댑터·옵티마이저 저장. MAX_TRAIN_MIN을 넘으면 저장하고 멈춘다.

  python day9_lora/train_lora.py --out day9_lora/runs/pod/train
"""
import argparse, json, os, pathlib, random, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import vlm_read as vr  # noqa: E402

PROMPT = (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8")


def answer(rows):
    parts = [json.dumps(r, ensure_ascii=False) for r in rows]
    head = '{"frames": ['
    spans, pos = [], len(head)
    for i, p in enumerate(parts):
        spans.append((pos, pos + len(p))); pos += len(p) + (2 if i < len(parts) - 1 else 0)
    return head + ", ".join(parts) + "]}", spans


def build(proc, w, device):
    import torch
    imgs = [vr.frame(w["clip"], t, 448) for t in w["ts"]]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(w["ts"]))
    user = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", "3")}]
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
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import LoraConfig, get_peft_model
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    max_min = float(os.environ.get("MAX_TRAIN_MIN", "45"))
    W = json.loads((HERE / "train_windows.json").read_text(encoding="utf-8"))["windows"]
    torch.manual_seed(0)
    proc = AutoProcessor.from_pretrained(a.model, revision=a.revision)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                     target_modules=r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$")
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})   # 1차 실행 OOM 뒤 추가(수식 변화 없음)
    base.enable_input_require_grads()
    model = get_peft_model(base, cfg); model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    total_opt = a.epochs * (len(W) // a.accum)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 20) * max(0.0, 1 - s / max(total_opt, 1)))
    rep = dict(windows=len(W), epochs=a.epochs, accum=a.accum, lr=a.lr, opt_steps_planned=total_opt, log=[], epochs_done=0,
               masked_tokens=0, mask_fallback=0, stopped_early=False)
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
        torch.save(dict(opt=opt.state_dict(), sched=sched.state_dict(), step=step), out / f"ckpt_ep{ep + 1}/opt.pt")
        rep["epochs_done"] = ep + 1 if not rep["stopped_early"] else ep + 0.5
        rep["train_min"] = round((time.monotonic() - t0) / 60, 2); rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
        (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        if rep["stopped_early"]:
            break
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)


if __name__ == "__main__":
    main()
