"""T6 학습 배선 점검 (S15P31E109-494). 성능 주장 없음: 작은 예제 4개에 일부러 과적합시켜 배선만 확인한다.

확인 항목(preregistration.md T6):
  1. 손실이 계산되고 줄어든다(60걸음 뒤 손실 ≤ 처음의 20%).
  2. 기울기가 LoRA 가중치에만 있고 0이 아니다. 기본 가중치는 바뀌지 않는다(체크섬).
  3. LoRA B 가중치가 0에서 바뀐다.
  4. 30걸음에서 어댑터·옵티마이저를 저장하고 새로 불러 이어 학습해도 손실이 처음으로 되돌아가지 않는다(중단·재개).
  5. 저장한 어댑터를 새 프로세스 상태로 다시 불러 같은 배치 손실이 학습 끝 손실과 1e-3 안에서 같다.
  6. 다시 불러온 모델로 예제 하나를 생성해 형식 검사를 통과하는지, 목표와 몇 장이 같은지 본다.
  7. 어댑터를 기본 모델에 합쳐(merge) 저장한다(vLLM 적용 시험은 t6_vllm_apply.py).

  python day8_gates/t6_train_wiring.py --out day8_gates/runs/pod/t6
"""
import argparse, hashlib, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
import vlm_read as vr  # noqa: E402
from read_overlap_id import parse_id  # noqa: E402

PROMPT = (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8")


def target_rows(teacher, ts):
    """t4 teacher_audit의 변환 규칙. 보류 프레임이 있는 창은 예제로 고르지 않는다(t6_examples.json에서 확인)."""
    rows = []
    for i, t in enumerate(ts):
        r = teacher[t]; verb = str(r.get("verb", "")).strip().lower(); obj = str(r.get("object", "")).strip().lower()
        if verb == "none":
            rows.append({"id": i + 1, "verb": "", "object": "", "state": "", "visibility": "not_visible"})
        else:
            rows.append({"id": i + 1, "verb": verb, "object": obj, "state": "", "visibility": "observed"})
    return rows


def build(proc, ex, device):
    import torch
    imgs = [vr.frame(ex["clip"], t, 448) for t in ex["ts"]]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ex["ts"]))
    user = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", "3")}]
    ans = json.dumps({"frames": ex["target"]}, ensure_ascii=False)
    msgs_p = [{"role": "user", "content": user}]
    msgs_f = msgs_p + [{"role": "assistant", "content": [{"type": "text", "text": ans}]}]
    kw = dict(tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
    p = proc.apply_chat_template(msgs_p, add_generation_prompt=True, **kw)
    f = proc.apply_chat_template(msgs_f, add_generation_prompt=False, **kw)
    n = p["input_ids"].shape[1]
    assert torch.equal(f["input_ids"][0, :n], p["input_ids"][0]), "프롬프트 접두가 일치하지 않는다(마스킹 불가)"
    labels = f["input_ids"].clone(); labels[:, :n] = -100
    f = {k: v.to(device) for k, v in f.items()}; f["labels"] = labels.to(device)
    return f, p, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--out", required=True)
    ap.add_argument("--steps", type=int, default=60)
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import LoraConfig, get_peft_model, PeftModel, set_peft_model_state_dict, get_peft_model_state_dict
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rep = dict(steps=a.steps, checks={}, losses=[], t={})
    log = lambda: (out / "t6_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    exs = json.loads((HERE / "t6_examples.json").read_text(encoding="utf-8"))["examples"]
    torch.manual_seed(0)
    t0 = time.monotonic()
    proc = AutoProcessor.from_pretrained(a.model, revision=a.revision)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
    rep["t"]["load_s"] = round(time.monotonic() - t0, 1)
    names = [n for n, m in base.named_modules() if isinstance(m, torch.nn.Linear)]
    rep["linear_name_sample"] = [n for n in names if "visual" not in n][:12]
    tgt = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$"
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.0, target_modules=tgt, task_type="CAUSAL_LM")
    probe_name = next(n for n, p in base.named_parameters() if "language_model" in n and n.endswith("q_proj.weight"))
    def ck(m, name):
        p = dict(m.named_parameters())[name]
        return hashlib.sha256(p.detach().float().cpu().numpy().tobytes()).hexdigest()[:16]
    base_ck0 = ck(base, probe_name)
    model = get_peft_model(base, cfg)
    ntrain = sum(p.numel() for p in model.parameters() if p.requires_grad)
    rep["trainable_params"] = ntrain
    rep["lora_modules"] = sum(1 for n, _ in model.named_modules() if n.endswith("lora_A"))
    batches = [build(proc, ex, "cuda") for ex in exs]
    rep["tokens_per_example"] = [int(b[0]["input_ids"].shape[1]) for b in batches]
    rep["answer_tokens"] = [int((b[0]["labels"] != -100).sum()) for b in batches]
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=2e-4)
    model.train()

    def step(i):
        f = batches[i % len(batches)][0]
        loss = model(**f).loss
        loss.backward()
        return loss
    def mean_loss():
        model.eval()
        with torch.no_grad():
            v = [float(model(**b[0]).loss) for b in batches]
        model.train()
        return sum(v) / len(v)
    L0 = mean_loss(); rep["loss_initial"] = L0
    torch.cuda.reset_peak_memory_stats()
    t1 = time.monotonic()
    half = a.steps // 2
    for i in range(half):
        loss = step(i)
        if i == 0:
            g_lora = [p.grad for n, p in model.named_parameters() if p.requires_grad]
            g_base = [p.grad for n, p in model.named_parameters() if not p.requires_grad]
            rep["checks"]["grad_lora_nonzero"] = sum(int(g is not None and float(g.abs().sum()) > 0) for g in g_lora) / len(g_lora)
            rep["checks"]["grad_base_none"] = all(g is None for g in g_base)
        opt.step(); opt.zero_grad(set_to_none=True)
        rep["losses"].append(round(float(loss), 4))
    L_half = mean_loss(); rep["loss_half"] = L_half
    # 중단: 어댑터·옵티마이저 저장
    model.save_pretrained(out / "ckpt_half")
    torch.save(dict(opt=opt.state_dict(), step=half), out / "ckpt_half/opt.pt")
    # 재개: LoRA 가중치를 0으로 망가뜨린 뒤 저장본에서 되살린다(새 프로세스 대신 같은 모델 객체에 다시 넣음)
    with torch.no_grad():
        for n, p in model.named_parameters():
            if p.requires_grad:
                p.zero_()
    rep["loss_after_wipe"] = mean_loss()
    from safetensors.torch import load_file
    sd = load_file(str(out / "ckpt_half/adapter_model.safetensors"))
    res = set_peft_model_state_dict(model, sd)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=2e-4)
    st = torch.load(out / "ckpt_half/opt.pt"); opt.load_state_dict(st["opt"])
    L_resume = mean_loss(); rep["loss_resumed"] = L_resume
    rep["checks"]["resume_matches_half"] = abs(L_resume - L_half) < 1e-3
    for i in range(half, a.steps):
        loss = step(i); opt.step(); opt.zero_grad(set_to_none=True)
        rep["losses"].append(round(float(loss), 4))
    rep["t"]["train_s"] = round(time.monotonic() - t1, 1)
    rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    L_end = mean_loss(); rep["loss_end"] = L_end
    rep["checks"]["loss_drop_to_20pct"] = L_end <= 0.2 * L0
    lora_b = [p for n, p in model.named_parameters() if "lora_B" in n]
    rep["checks"]["lora_B_changed"] = all(float(p.abs().sum()) > 0 for p in lora_b)
    log()
    model.save_pretrained(out / "adapter")
    # 다시 불러오기(기본 모델을 새로 올림)
    del model, base, opt; torch.cuda.empty_cache()
    base2 = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
    rep["checks"]["base_unchanged"] = ck(base2, probe_name) == base_ck0
    m2 = PeftModel.from_pretrained(base2, out / "adapter"); m2.eval()
    with torch.no_grad():
        L_re = sum(float(m2(**b[0]).loss) for b in batches) / len(batches)
    rep["loss_reloaded"] = L_re
    rep["checks"]["reload_matches_end"] = abs(L_re - L_end) < 1e-3
    gens = []
    for b, ex in zip(batches, exs):
        p = {k: v.to("cuda") for k, v in b[1].items()}
        with torch.no_grad():
            g = m2.generate(**p, max_new_tokens=600, do_sample=False)
        txt = proc.batch_decode(g[:, p["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        ok, rows, _ = parse_id(txt, ex["ts"])
        same = sum((r["verb"], r["object"]) == (t["verb"], t["object"]) for r, t in zip(rows, ex["target"]))
        gens.append(dict(clip=ex["clip"], ok=ok, frames_same_as_target=same, n=len(ex["ts"]), text=txt))
    rep["generate_reloaded"] = gens
    rep["checks"]["generate_format_ok"] = all(g["ok"] for g in gens)
    # 합친 모델 저장(vLLM 적용 시험 대안 경로)
    merged = m2.merge_and_unload()
    merged.save_pretrained(out / "merged", safe_serialization=True); proc.save_pretrained(out / "merged")
    rep["t"]["total_s"] = round(time.monotonic() - t0, 1)
    log()
    print(json.dumps({k: rep[k] for k in ("checks", "loss_initial", "loss_half", "loss_resumed", "loss_end", "loss_reloaded", "peak_mem_gb", "t")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
