"""등록 G: 경계 보상 GRPO 시범(직접 짠 작은 루프, TRL·vLLM 없이 HF generate). 조사 2차 문서 10.4절 최소 구성을 단순화했다.

python grpo.py --init <SFT 어댑터> --windows grpo_windows.json --out out/g1 --n 320 --g 4
- 창마다 지금 판독 지시문(c435 prompt_read.txt)으로 답을 G개 뽑는다(temperature 1.0).
- 보상: JSON 형식 실패 −1. 아니면 대상 바뀜 F + 0.5 × 행위 바뀜 F(±3초 일대일, 사람 경계 = EK100 학습 구간 공개 주석, make_grpo.py),
  예측 바뀜이 정답의 2배(최소 2)를 넘으면 −0.3. 정답과 예측이 모두 없으면 그 층 F = 1.
- 같은 창 G개 보상의 평균·표준편차로 이점을 정규화(GRPO). 한 번 뽑은 답으로 한 번만 갱신(비율 = 1, 자르기 없음), KL 없음(β = 0).
  손실 = −이점 × 답 토큰 평균 로그확률. 창 accum개마다 한 번 갱신.
"""
import argparse, json, math, os, pathlib, random, re, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "c435"))
import vlm_read as vr  # noqa: E402

PROMPT = (HERE / "c435" / "prompt_read.txt").read_text(encoding="utf-8")


def norm(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def match(pred, ref, tol):
    used, tp = set(), 0
    for p in sorted(pred):
        best = None
        for j, r in enumerate(ref):
            if j not in used and abs(p - r) <= tol and (best is None or abs(p - r) < abs(p - ref[best])):
                best = j
        if best is not None:
            used.add(best); tp += 1
    return tp


def f1(pred, ref, tol=3.0):
    if not pred and not ref:
        return 1.0
    return 2 * match(pred, ref, tol) / (len(pred) + len(ref))


def reward(text, w):
    try:
        v = vr.first_json(text)
    except Exception:
        return -1.0, None
    if not vr.valid(v, list(range(1, len(w["ts"]) + 1))):
        return -1.0, None
    fr = {r["id"]: r for r in v["frames"]}
    obj = [norm(fr[i + 1].get("object")) for i in range(len(w["ts"]))]
    act = [(norm(fr[i + 1].get("verb")), o) for i, o in enumerate(obj)]
    mid = lambda i: (w["ts"][i - 1] + w["ts"][i]) / 2
    po = [mid(i) for i in range(1, len(obj)) if obj[i] != obj[i - 1]]
    pa = [mid(i) for i in range(1, len(act)) if act[i] != act[i - 1]]
    r = f1(po, w["gt_obj"]) + 0.5 * f1(pa, w["gt_act"])
    if len(po) > max(2, 2 * len(w["gt_obj"])):
        r -= 0.3
    return r, dict(po=len(po), go=len(w["gt_obj"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--init", required=True)
    ap.add_argument("--windows", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=320)
    ap.add_argument("--g", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--max-new", type=int, default=450)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import PeftModel
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    max_min = float(os.environ.get("MAX_TRAIN_MIN", "60"))
    W = json.loads((HERE / a.windows).read_text(encoding="utf-8"))["windows"]
    rng = random.Random(a.seed); W = [w for w in W if w["gt_obj"] or w["gt_act"]]; rng.shuffle(W); W = W[:a.n]
    torch.manual_seed(a.seed)
    proc = AutoProcessor.from_pretrained(a.model, revision=a.revision)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, revision=a.revision, torch_dtype=torch.bfloat16, device_map="cuda")
    model = PeftModel.from_pretrained(base, a.init, is_trainable=True)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    kw = dict(tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False)
    rep = dict(init=a.init, n=len(W), g=a.g, accum=a.accum, lr=a.lr, seed=a.seed, log=[], fmt_fail=0, samples=0, skipped_same_reward=0, stopped_early=False)
    t0 = time.monotonic(); rs_run = []
    for i, w in enumerate(W):
        imgs = [vr.frame(w["clip"], t, 448) for t in w["ts"]]
        lay = "\n".join(f"Image {k + 1}: second {t}" for k, t in enumerate(w["ts"]))
        user = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(w.get("every", 3)))}]
        p = proc.apply_chat_template([{"role": "user", "content": user}], add_generation_prompt=True, **kw)
        p = {k: v.to("cuda") for k, v in p.items()}
        n = p["input_ids"].shape[1]
        model.eval(); seqs, texts = [], []
        with torch.no_grad():
            for _ in range(a.g):
                o = model.generate(**p, do_sample=True, temperature=1.0, top_p=1.0, max_new_tokens=a.max_new)
                seqs.append(o[0, n:]); texts.append(proc.tokenizer.decode(o[0, n:], skip_special_tokens=True))
        rw = [reward(t, w)[0] for t in texts]
        rep["samples"] += len(rw); rep["fmt_fail"] += sum(r == -1.0 for r in rw); rs_run += rw
        mu = sum(rw) / len(rw); sd = math.sqrt(sum((r - mu) ** 2 for r in rw) / len(rw))
        if sd < 1e-6:
            rep["skipped_same_reward"] += 1
        else:
            model.train()
            for s, r in zip(seqs, rw):
                adv = (r - mu) / (sd + 1e-4)
                ids = torch.cat([p["input_ids"], s.unsqueeze(0)], dim=1)
                att = torch.ones_like(ids)
                extra = {}
                for k, v in p.items():   # 프롬프트 길이 [1, n]인 보조 배열(예: mm_token_type_ids)은 답 길이만큼 0으로 늘린다
                    if k in ("input_ids", "attention_mask"):
                        continue
                    if torch.is_tensor(v) and v.dim() == 2 and v.shape[0] == 1 and v.shape[1] == n:
                        v = torch.cat([v, torch.zeros(1, s.shape[0], dtype=v.dtype, device=v.device)], dim=1)
                    extra[k] = v
                logits = model(input_ids=ids, attention_mask=att, **extra).logits[:, n - 1:-1].float()
                lp = torch.log_softmax(logits, -1).gather(-1, s.view(1, -1, 1)).squeeze(-1)
                mask = (s != proc.tokenizer.pad_token_id).float().view(1, -1)
                loss = -(adv * (lp * mask).sum() / mask.sum().clamp(min=1)) / (a.g * a.accum)
                loss.backward()
        if (i + 1) % a.accum == 0:
            torch.nn.utils.clip_grad_norm_(params, 1.0); opt.step(); opt.zero_grad(set_to_none=True)
        if (i + 1) % 10 == 0:
            rep["log"].append(dict(window=i + 1, reward_mean=round(sum(rs_run) / len(rs_run), 4), min=round((time.monotonic() - t0) / 60, 2)))
            print(json.dumps(rep["log"][-1]), flush=True); rs_run = []
        if (time.monotonic() - t0) / 60 > max_min:
            rep["stopped_early"] = True; break
    model.save_pretrained(out / "ckpt_final")
    rep["windows_done"] = i + 1; rep["train_min"] = round((time.monotonic() - t0) / 60, 2); rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)


if __name__ == "__main__":
    main()
