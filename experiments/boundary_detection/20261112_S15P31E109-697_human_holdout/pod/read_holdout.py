"""마디 1-카: 합친 2B(볼륨 s15p31e109-serving/models/ingr_trainA_ep2_merged)로 기준 방식(마디 1-바 방식 다)과 후보 방식의 2B 단계를 판독한다.
Runpod Pod 안에서 실행. 정의는 ../PREREG.md 2절. 모든 2B 요청은 하나씩 차례로 보낸다(동시 요청 1).

python read_holdout.py --model <합친 모델> --jobs <jobs.json> --frames <frames 폴더> --out <출력 폴더> [--limit N]

한 실행 = llm.reset_prefix_cache() 한 번 → 구간마다 차례로
  (1) free_nc : FREE_TOOL(1280 1장) 자유 답. 1-바 read_seq.py의 free_nc와 같은 요청.
  (2) 영상마다 na_list(1-바 read_seq.py 그대로)로 목록 lists["nc"]를 만든다.
  (3) greedy  : PICK_ING(1280 1장, 목록 = lists["nc"]) 탐욕 답 = 기준 방식(1-바 방식 다)의 답. 1-아 read_topk.py와 같은 요청.
  (4) score   : 같은 요청에 후보 답(목록 이름 + none + other)을 붙여 답 글자의 로그 확률을 잰다(1-아 read_topk.py 그대로).
                이 확률 순위 상위 5개에서 other를 뺀 것이 후보 방식(1-자 가지 나)의 선택지다.
출력: <out>/{free_nc,greedy,score}.jsonl, lists.json, run.json
read_seq.py·read_topk.py에서 바꾼 것: 자료 묶음 인자(--ds) 대신 jobs.json 하나, 지시문 파일 위치, 단계 셋을 한 실행에 이음. 식·지시문·엔진 설정은 그대로다.
"""
import argparse, collections as CC, json, math, pathlib, re, time

HERE = pathlib.Path(__file__).resolve().parent
END = "<|im_end|>"


# ---------- 1-바 read_seq.py 그대로 ----------
def parse_obj(text):
    if not text:
        return ""
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        try:
            v = json.loads(m.group(0)).get("object")
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            pass
    m = re.search(r'"object"\s*:\s*"([^"]*)"', text)
    return m.group(1).strip().lower() if m else ""


def norm_word(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    for e in ("oes", "ches", "shes", "sses", "xes"):
        if w.endswith(e):
            return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def name_key(s):
    s = re.sub(r"\s+", " ", (s or "").strip().strip("\"'.").lower())
    return " ".join(norm_word(w) for w in s.split(" ")) if s else ""


def na_list(free_names):
    cnt = CC.Counter(); first = {}; spell = CC.defaultdict(CC.Counter); order = {}
    for i, n in enumerate(free_names):
        k = name_key(n)
        if k in ("", "none", "other"):
            continue
        cnt[k] += 1; first.setdefault(k, i); spell[k][n.strip().lower()] += 1
        order.setdefault((k, n.strip().lower()), i)
    need = 2 if len(free_names) >= 10 else 1
    keys = sorted((k for k in cnt if cnt[k] >= need), key=lambda k: (-cnt[k], first[k]))
    return [min(spell[k], key=lambda s: (-spell[k][s], order[(k, s)])) for k in keys]


# ---------- 1-아 read_topk.py 그대로 ----------
def answer(name):
    return json.dumps({"object": name}, ensure_ascii=False) + END


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--jobs", required=True); ap.add_argument("--frames", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="영상마다 앞 구간 몇 개만(시험용)")
    a = ap.parse_args()
    PR = json.loads((HERE / "prompts_seq.json").read_text(encoding="utf-8"))
    J = json.loads(pathlib.Path(a.jobs).read_text(encoding="utf-8"))["jobs"]
    if a.limit:
        J = [j for j in J if j["seg"] < a.limit]
    FR = pathlib.Path(a.frames)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    if (out / "run.json").exists():
        print("건너뜀(이미 있음)", out, flush=True); return

    from PIL import Image
    from vllm import LLM, SamplingParams
    import torch, vllm
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=None, max_model_len=8192, limit_mm_per_prompt={"image": 25}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32, tensor_parallel_size=1)
    tok = llm.get_tokenizer()
    rec = dict(model=a.model, gpu=torch.cuda.get_device_name(0), vllm=vllm.__version__, load_s=round(time.monotonic() - t0, 1), checks=[],
               started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    try:
        llm.reset_prefix_cache(); rec["prefix_cache_reset"] = True
    except Exception as e:  # noqa: BLE001
        rec["prefix_cache_reset"] = f"실패: {e!r}"[:200]
    kw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    sp_g = SamplingParams(temperature=0, max_tokens=64)
    sp_s = SamplingParams(temperature=0, max_tokens=1, prompt_logprobs=0)

    def img(j):
        return Image.open(FR / "1280" / j["clip"] / f"{j['t']:05d}.jpg").convert("RGB")

    def conv(im, text):
        return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im}, {"type": "text", "text": text}]}]

    # (1) 자유 답
    t1 = time.monotonic(); ff = open(out / "free_nc.jsonl", "w", encoding="utf-8"); free = []
    for k, j in enumerate(J):
        r = llm.chat([conv(img(j), PR["FREE_TOOL"])], sp_g, **kw)[0]
        row = dict(j, text=r.outputs[0].text, in_tokens=len(r.prompt_token_ids), out_tokens=len(r.outputs[0].token_ids))
        free.append(row); ff.write(json.dumps(row, ensure_ascii=False) + "\n")
        if k % 100 == 0:
            ff.flush(); print("free", k, len(J), round(time.monotonic() - t1, 1), flush=True)
    ff.close(); rec["free_s"] = round(time.monotonic() - t1, 1)
    # (2) 목록
    by = CC.defaultdict(list)
    for r in sorted(free, key=lambda r: (r["clip"], r["seg"])):
        by[r["clip"]].append(parse_obj(r["text"]))
    LISTS = {c: na_list(v) for c, v in by.items()}
    (out / "lists.json").write_text(json.dumps({"nc": LISTS}, ensure_ascii=False, indent=1), encoding="utf-8")
    rec["empty_lists"] = sum(1 for v in LISTS.values() if not v)
    # (3)(4) 탐욕 답과 후보 확률
    t1 = time.monotonic(); n_score = 0
    fg = open(out / "greedy.jsonl", "w", encoding="utf-8"); fs = open(out / "score.jsonl", "w", encoding="utf-8")
    for k, j in enumerate(J):
        im = img(j)
        text = PR["PICK_ING"].format(items=", ".join(LISTS[j["clip"]]))
        g = llm.chat([conv(im, text)], sp_g, **kw)[0]
        fg.write(json.dumps(dict(j, text=g.outputs[0].text, in_tokens=len(g.prompt_token_ids), out_tokens=len(g.outputs[0].token_ids)), ensure_ascii=False) + "\n")
        gen = tok.apply_chat_template([{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": text}]}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        cands = list(dict.fromkeys(list(LISTS[j["clip"]]) + ["none", "other"]))
        sc = {}
        for c in cands:
            r = llm.generate([{"prompt": gen + answer(c), "multi_modal_data": {"image": im}}], sp_s, use_tqdm=False)[0]
            ids = list(r.prompt_token_ids); n_score += 1
            n0 = len(g.prompt_token_ids)
            if ids[:n0] != list(g.prompt_token_ids):
                rec["prefix_mismatch"] = rec.get("prefix_mismatch", 0) + 1
            if c == cands[0] and k < 3:
                rec["checks"].append(dict(seg=k, chat_len=n0, full_len=len(ids), answer_ids=ids[n0:]))
            lp = [list(d.values())[0].logprob if d else None for d in r.prompt_logprobs]
            lps = [x for x in lp[n0:]]
            sc[c] = dict(lp=sum(lps), ntok=len(lps), toks=ids[n0:])
        tot = max(v["lp"] for v in sc.values())
        Z = tot + math.log(sum(math.exp(v["lp"] - tot) for v in sc.values()))
        fs.write(json.dumps(dict(clip=j["clip"], seg=j["seg"], t=j["t"], cands={c: dict(lp=v["lp"], p=math.exp(v["lp"] - Z), ntok=v["ntok"]) for c, v in sc.items()}), ensure_ascii=False) + "\n")
        if k % 50 == 0:
            fg.flush(); fs.flush(); print("pick", k, len(J), round(time.monotonic() - t1, 1), flush=True)
    fg.close(); fs.close()
    rec.update(segs=len(J), score_calls=n_score, pick_s=round(time.monotonic() - t1, 1), ended=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    (out / "run.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE", json.dumps({k: v for k, v in rec.items() if k != "checks"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
