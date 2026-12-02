"""27B 판독 LoRA 추가 학습(마디 4-14). 학생 입력은 앱의 빠른 설정 그대로, 목표는 선생 답이다.

입력(앱과 같음): 창의 사진을 app_flow.sheets()로 12장씩 묶은 묶음 사진(칸 가로 448) + app_flow.read_prompt(시각, 묶음 수, 3),
  생각 끔(enable_thinking=False) 채팅 틀. 701 run_pod.py chat_fn과 같이 사진들 뒤에 글.
목표: "```json\n" + {"seconds": [선생 줄]} + "\n```" + 끝 토큰. 4-7 27B가 실제로 낸 답과 같은 감싸기다.
창: 클립마다 앞에서부터 48장(묶음 사진 4장)씩 겹치지 않게, 마지막 남은 12장 이상도 창으로. 선생 줄이 창 사진의 75% 미만이면 버린다.
  선생이 빠뜨린 시각은 바로 앞(없으면 뒤) 시각의 줄을 복사해 채운다(채운 수를 센다).
LoRA: r16 α32 dropout 0.05, 언어 모델 q·k·v·o·gate·up·down(1-다-1의 언어 쪽과 같은 이름 규칙), 시각 인코더는 학습하지 않는다.
묶음 1 × 누적 8, AdamW lr 1e-4, 앞 3걸음 예열 뒤 직선 감소, 2바퀴, MAX_TRAIN_MIN분이 지나면 멈춘다. 손실은 답 토큰만.
python train_27b.py --model <27B 폴더> --frames <frames 폴더> --manifest <manifest.json> --teacher <선생 결과 폴더> --out <출력>
"""
import argparse, io, json, os, pathlib, random, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402

WIN, MIN_LAST, MIN_COVER = 48, 12, 0.75


def windows(man, teacher):
    W, st = [], dict(clips=0, windows=0, dropped_low_cover=0, filled=0, rows=0)
    for v, m in man.items():
        p = teacher / f"{v}.json"
        if not p.exists():
            continue
        rows = {int(r["t"]): r for r in json.loads(p.read_text(encoding="utf-8"))["rows"]}
        st["clips"] += 1
        times = m["times"]
        for i in range(0, len(times), WIN):
            ts = times[i:i + WIN]
            if len(ts) < MIN_LAST:
                continue
            have = [t for t in ts if t in rows]
            if len(have) < MIN_COVER * len(ts):
                st["dropped_low_cover"] += 1; continue
            tgt = []
            for t in ts:
                r = rows.get(t)
                if r is None:
                    prev = [x for x in have if x < t]; nxt = [x for x in have if x > t]
                    r = rows[prev[-1]] if prev else rows[nxt[0]]; st["filled"] += 1
                tgt.append(dict(t=t, verb=r["verb"], object=r["object"], desc=r["desc"]))
            W.append(dict(clip=v, ts=ts, target=tgt)); st["windows"] += 1; st["rows"] += len(ts)
    return W, st


def answer(rows):
    return "```json\n" + json.dumps({"seconds": rows}, ensure_ascii=False) + "\n```"


def build(proc, frames_dir, w, device):
    import torch
    from PIL import Image
    fr = [(t, (frames_dir / w["clip"] / f"{t}.jpg").read_bytes()) for t in w["ts"]]
    sh = app_flow.sheets(fr)
    imgs = [Image.open(io.BytesIO(b)).convert("RGB") for b in sh]
    text = app_flow.read_prompt(w["ts"], len(sh), 3)
    user = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": text}]
    p = proc.apply_chat_template([{"role": "user", "content": user}], add_generation_prompt=True, tokenize=True, return_dict=True,
                                 return_tensors="pt", enable_thinking=False)
    ans = proc.tokenizer(answer(w["target"]) + "<|im_end|>", add_special_tokens=False, return_tensors="pt")["input_ids"]
    L, A = p["input_ids"].shape[1], ans.shape[1]
    f = {}
    for k, v in p.items():
        if hasattr(v, "shape") and v.dim() == 2 and v.shape[0] == 1 and v.shape[1] == L:
            fill = ans if k == "input_ids" else (torch.ones_like(ans) if k == "attention_mask" else torch.zeros_like(ans))
            f[k] = torch.cat([v, fill.to(v.dtype)], dim=1)
        else:
            f[k] = v
    return {k: (v.to(device) if hasattr(v, "to") else v) for k, v in f.items()}, ans.to(device), L + A


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--frames", required=True); ap.add_argument("--manifest", required=True)
    ap.add_argument("--teacher", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=2); ap.add_argument("--accum", type=int, default=8); ap.add_argument("--lr", type=float, default=1e-4)
    a = ap.parse_args()
    import torch
    import torch.nn.functional as Fn
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import LoraConfig, get_peft_model
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["videos"]
    W, wst = windows(man, pathlib.Path(a.teacher))
    (out / "windows_stats.json").write_text(json.dumps(wst, indent=1), encoding="utf-8")
    (out / "windows.json").write_text(json.dumps(W, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(wst), flush=True)
    max_min = float(os.environ.get("MAX_TRAIN_MIN", "90"))
    torch.manual_seed(0)
    proc = AutoProcessor.from_pretrained(a.model)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda")
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                     target_modules=r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$")
    model = get_peft_model(base, cfg); model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    total_opt = max(1, a.epochs * (len(W) // a.accum))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 3) * max(0.0, 1 - s / total_opt))
    rep = dict(windows=len(W), window_stats=wst, epochs=a.epochs, accum=a.accum, lr=a.lr, opt_steps_planned=total_opt, lora="r16 a32 d0.05 language q,k,v,o,gate,up,down",
               trainable_params=sum(p.numel() for p in params), log=[], epochs_done=0, stopped_early=False, max_tokens=0, keep_logits=None)
    t0 = time.monotonic(); step = 0; run = []
    torch.cuda.reset_peak_memory_stats()
    keep_ok = True
    for ep in range(a.epochs):
        order = list(range(len(W))); random.Random(ep).shuffle(order)
        for i, wi in enumerate(order):
            f, ans, n = build(proc, pathlib.Path(a.frames), W[wi], "cuda")
            rep["max_tokens"] = max(rep["max_tokens"], n)
            A = ans.shape[1]
            if keep_ok:
                try:
                    lg = model(**f, logits_to_keep=A + 1).logits
                    if lg.shape[1] != A + 1:
                        raise TypeError("logits_to_keep ignored")
                    rep["keep_logits"] = True
                except TypeError:
                    keep_ok = False; rep["keep_logits"] = False
            if not keep_ok:
                lg = model(**f).logits[:, -(A + 1):]
            loss = Fn.cross_entropy(lg[0, :-1].float(), ans[0]) / a.accum
            loss.backward(); run.append(float(loss) * a.accum); del lg, loss
            if (i + 1) % a.accum == 0:
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                opt.step(); sched.step(); opt.zero_grad(set_to_none=True); step += 1
                rep["log"].append(dict(step=step, ep=ep, loss=round(sum(run) / len(run), 4), lr=sched.get_last_lr()[0],
                                       min=round((time.monotonic() - t0) / 60, 2), peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 1)))
                print(json.dumps(rep["log"][-1]), flush=True); run = []
                if (time.monotonic() - t0) / 60 > max_min:
                    rep["stopped_early"] = True; break
        model.save_pretrained(out / f"ckpt_ep{ep + 1}")
        rep["epochs_done"] = ep + 1 if not rep["stopped_early"] else ep + 0.5
        rep["train_min"] = round((time.monotonic() - t0) / 60, 2); rep["peak_mem_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
        (out / "train_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        if rep["stopped_early"]:
            break
    print(json.dumps({k: v for k, v in rep.items() if k != "log"}), flush=True)


if __name__ == "__main__":
    main()
