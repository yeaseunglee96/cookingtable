"""871: 운영 27B(793 LoRA)에서 이어 학습한다. 731 pod/train27.py(4-15 학습기 그대로)를 복사해 아래 세 곳만 바꿨다.
  ① --init-adapter: 새 LoRA를 만들지 않고 793 어댑터(sha256 b351a2c9…)를 학습 가능 상태로 불러 이어 학습한다
     (설정은 793 recovery_merge.py와 같은 r16·α32·dropout0.05, 대상 모듈 = 어댑터 파일의 496개 이름).
  ② --epochs: examples.json의 epochs 대신 명령줄 값을 쓸 수 있다. ③ 손실 기록을 예제 종류(kind)별로도 남긴다.
원래 설명(4-15):

입력 = 27B가 채점 때 받는 것과 같은 꼴: 사용자 글 하나에 묶음 사진 몇 장 + read_prompt 글, 생각 끔 생성 머리(add_generation_prompt, enable_thinking=False).
목표 = 그 뒤에 이어 붙인 Sonnet 판독 JSON + <|im_end|>. 손실은 목표 토큰에만 건다(사진·지시문 토큰은 빼서 lm_head를 목표 위치에서만 계산).
LoRA: r16, α32, dropout 0.05, 언어 모델의 선형층(q·k·v·o·gate·up·down과 선형 주의층의 입력·출력 사영)만. 시각 부분은 고정.
AdamW lr 1e-4, 처음 10걸음 예열 후 직선 감소, 누적 4, 기울기 자르기 1.0, 섞는 순서 시드 = 바퀴 번호. MAX_TRAIN_MIN을 넘으면 그 자리에서 멈추고 저장.
끝나면 어댑터(out/adapter)를 저장하고, 같은 GPU에서 기본 가중치에 합쳐 out_merged에 bf16으로 저장한다(vLLM이 4-7과 같은 설정으로 띄운다).

python train27.py --model <27B 폴더> --data <학습 자료 폴더(examples.json, sheets/)> --out <어댑터 폴더> --merged <합친 모델 폴더>
"""
import argparse, json, os, pathlib, random, re, shutil, time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--merged", required=True)
    ap.add_argument("--lr", type=float, default=1e-4); ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="앞 몇 예제만(점검용)")
    ap.add_argument("--init-adapter", default=""); ap.add_argument("--epochs", type=int, default=0)
    a = ap.parse_args()
    import torch
    import torch.nn.functional as F
    from PIL import Image
    from transformers import AutoProcessor, AutoModelForImageTextToText
    from peft import LoraConfig, PeftModel, get_peft_model
    from safetensors import safe_open
    data, out = pathlib.Path(a.data), pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    E = json.loads((data / "examples.json").read_text(encoding="utf-8"))
    W = E["examples"][:a.limit] if a.limit else E["examples"]; epochs = a.epochs or E["epochs"]
    max_min = float(os.environ.get("MAX_TRAIN_MIN", "150"))
    torch.manual_seed(0)
    proc = AutoProcessor.from_pretrained(a.model)
    tok = proc.tokenizer
    base = AutoModelForImageTextToText.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda")
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    names = [n for n, m in base.named_modules() if isinstance(m, torch.nn.Linear)]
    pat = re.compile(r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj|in_proj_qkvz|in_proj_ba|in_proj_qkv|in_proj_z|in_proj_b|in_proj_a|out_proj)$")
    tgt = [n for n in names if pat.match(n)]
    if a.init_adapter:
        ad = pathlib.Path(a.init_adapter)
        with safe_open(str(ad / "adapter_model.safetensors"), framework="pt") as f:
            keys = list(f.keys())
        tgt = [k.removeprefix("base_model.model.").removesuffix(".lora_A.weight") for k in keys if k.endswith(".lora_A.weight")]
        assert len(keys) == 992 and len(tgt) == 496, (len(keys), len(tgt))
        cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=tgt, base_model_name_or_path=a.model)
        cfg.save_pretrained(ad)
        model = PeftModel.from_pretrained(base, ad, is_trainable=True)
    else:
        cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=tgt)
        model = get_peft_model(base, cfg)
    core = model.base_model.model           # Qwen3_5ForConditionalGeneration
    inner, head = core.model, core.lm_head
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    total_opt = max(1, epochs * len(W) // a.accum)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * max(0.0, 1 - s / total_opt))
    end_ids = tok("<|im_end|>", add_special_tokens=False)["input_ids"]
    rep = dict(init_adapter=a.init_adapter, kinds={k: sum(1 for w in W if w.get("kind", "read") == k) for k in {w.get("kind", "read") for w in W}}, kind_loss={}, examples=len(W), epochs=epochs, accum=a.accum, lr=a.lr, opt_steps_planned=total_opt, lora=dict(r=16, alpha=32, dropout=0.05),
               target_suffixes=sorted({n.split(".")[-1] for n in tgt}), target_modules=len(tgt), trainable_params=sum(p.numel() for p in params),
               log=[], stopped_early=False, max_tokens=0, target_tokens=0)
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)

    def build(w):
        imgs = [Image.open(data / s).convert("RGB") for s in w["sheets"]]
        msgs = [{"role": "user", "content": [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": w["prompt"]}]}]
        p = proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
        ans = tok(w["target"], add_special_tokens=False)["input_ids"] + end_ids
        n = p["input_ids"].shape[1]
        f = dict(p)
        f["input_ids"] = torch.cat([p["input_ids"], torch.tensor([ans])], 1)
        f["attention_mask"] = torch.ones_like(f["input_ids"])
        if "mm_token_type_ids" in f:
            f["mm_token_type_ids"] = torch.cat([p["mm_token_type_ids"], torch.zeros((1, len(ans)), dtype=p["mm_token_type_ids"].dtype)], 1)
        return {k: (v.to("cuda") if hasattr(v, "to") else v) for k, v in f.items()}, n

    t0 = time.monotonic(); step = 0; run = []; stop = False
    torch.cuda.reset_peak_memory_stats()
    for ep in range(epochs):
        order = list(range(len(W))); random.Random(ep).shuffle(order)
        for i, wi in enumerate(order):
            f, n = build(W[wi])
            L = f["input_ids"].shape[1]; rep["max_tokens"] = max(rep["max_tokens"], int(L)); rep["target_tokens"] += int(L - n) if ep == 0 else 0
            h = inner(**f).last_hidden_state[:, n - 1:L - 1]
            logits = head(h).float()
            loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]), f["input_ids"][:, n:].reshape(-1)) / a.accum
            loss.backward(); run.append(float(loss) * a.accum)
            kl = rep["kind_loss"].setdefault(f"{ep}:{W[wi].get('kind', 'read')}", [0.0, 0]); kl[0] += float(loss) * a.accum; kl[1] += 1
            del h, logits, loss, f
            if (i + 1) % a.accum == 0 or i + 1 == len(order):
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                opt.step(); sched.step(); opt.zero_grad(set_to_none=True); step += 1
                if step % 5 == 0 or step == 1:
                    rep["log"].append(dict(step=step, ep=ep, seen=i + 1, loss=round(sum(run) / len(run), 4), lr=sched.get_last_lr()[0],
                                           min=round((time.monotonic() - t0) / 60, 2), peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 1)))
                    print(json.dumps(rep["log"][-1]), flush=True); run = []
                if (time.monotonic() - t0) / 60 > max_min:
                    rep["stopped_early"] = True; stop = True; break
        rep["epochs_done"] = ep + (0.5 if stop else 1)
        if stop:
            break
    rep["opt_steps_done"] = step; rep["train_min"] = round((time.monotonic() - t0) / 60, 2)
    rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    model.save_pretrained(out / "adapter")
    (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved adapter", flush=True)
    t1 = time.monotonic()
    model.eval()
    merged = model.merge_and_unload()
    md = pathlib.Path(a.merged); md.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(md, safe_serialization=True, max_shard_size="5GB")
    proc.save_pretrained(md)
    for x in pathlib.Path(a.model).iterdir():   # 기본 폴더의 설정 파일 가운데 합친 폴더에 없는 것(가중치 제외)을 복사
        if x.is_file() and not x.name.endswith((".safetensors", ".bin")) and x.name != "model.safetensors.index.json" and not (md / x.name).exists():
            shutil.copy(x, md / x.name)
    rep["merge_save_min"] = round((time.monotonic() - t1) / 60, 2)
    (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)


if __name__ == "__main__":
    main()
