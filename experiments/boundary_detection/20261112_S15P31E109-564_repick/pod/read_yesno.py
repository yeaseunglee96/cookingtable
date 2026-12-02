"""마디 1-자 가지 (가): 2B가 후보 이름마다 "손이 다루는 것이 이것인가"에 예·아니오로 답할 확률을 잰다. Runpod Pod 안에서 실행. 정의는 ../PREREG.md 3절.

python read_yesno.py --model <합친 모델> --ds locked=<jobs.json>,<frames>,<cands.json> --ds ek11=... --out <출력 폴더> [--limit N]

cands.json: {"<clip>|<seg>": [후보 이름, ...]} (마디 1-아 확률 순위 상위 5개에서 "other"를 뺀 것, 순위 순서). 로컬 repick.py cands가 만든다.
자료마다 시작 전 llm.reset_prefix_cache() 한 번 → 구간마다, 후보마다 차례로(동시 요청 1):
  (1) chat  : YESNO 지시문 + 1280 구간 대표 사진 1장으로 llm.chat 하나(temperature 0, 최대 16토큰). 탐욕 답 글자와 요청 토큰을 남긴다.
  (2) score : 같은 요청 뒤에 답 '{"answer": "yes"}<|im_end|>'와 '{"answer": "no"}<|im_end|>'를 각각 붙여(teacher forcing)
              생성 프롬프트(생각 끔) 뒤 모든 토큰의 로그 확률 합을 잰다. llm.generate([하나], max_tokens=1, prompt_logprobs=0).
  p_yes = exp(lp_yes) / (exp(lp_yes) + exp(lp_no)).
  확인: (2)의 앞부분 토큰이 (1)의 요청 토큰과 다르면 prefix_mismatch를 센다.
출력: <out>/<ds>/yesno.jsonl(후보마다 한 줄), run.json ; <out>/summary.json
"""
import argparse, json, math, pathlib, time

HERE = pathlib.Path(__file__).resolve().parent
END = "<|im_end|>"
NONE_SHOWN = "nothing (the hands are not handling anything)"


def ans(a):
    return json.dumps({"answer": a}, ensure_ascii=False) + END


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--ds", action="append", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="자료마다 앞 구간 몇 개만(시험용). 0이면 전부")
    a = ap.parse_args()
    PR = json.loads((HERE / "prompts_repick.json").read_text(encoding="utf-8"))
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)

    from PIL import Image
    from vllm import LLM, SamplingParams
    import torch, vllm
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=None, max_model_len=8192, limit_mm_per_prompt={"image": 25}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32, tensor_parallel_size=1)
    tok = llm.get_tokenizer()
    summ = dict(model=a.model, gpu=torch.cuda.get_device_name(0), vllm=vllm.__version__, load_s=round(time.monotonic() - t0, 1), runs=[])
    sp_g = SamplingParams(temperature=0, max_tokens=16)
    sp_s = SamplingParams(temperature=0, max_tokens=1, prompt_logprobs=0)
    kw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)

    for s in a.ds:
        name, rest = s.split("=", 1); jp, fp, cp = rest.split(",", 2)
        J = json.loads(pathlib.Path(jp).read_text(encoding="utf-8")); FR = pathlib.Path(fp)
        CANDS = json.loads(pathlib.Path(cp).read_text(encoding="utf-8"))
        rdir = out / name
        if (rdir / "run.json").exists():
            print("건너뜀(이미 있음)", name, flush=True); continue
        rdir.mkdir(parents=True, exist_ok=True)
        rec = dict(ds=name, started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), checks=[], prefix_mismatch=0)
        try:
            llm.reset_prefix_cache(); rec["prefix_cache_reset"] = True
        except Exception as e:  # noqa: BLE001
            rec["prefix_cache_reset"] = f"실패: {e!r}"[:200]
        jobs = sorted(J["jobs"], key=lambda j: (j["clip"], j["seg"]))
        jobs = jobs[: a.limit] if a.limit else jobs
        fo = open(rdir / "yesno.jsonl", "w", encoding="utf-8")
        t1 = time.monotonic(); n_req = 0
        for k, j in enumerate(jobs):
            im = Image.open(FR / "1280" / j["clip"] / f"{j['t']:05d}.jpg").convert("RGB")
            for c in CANDS[f"{j['clip']}|{j['seg']}"]:
                text = PR["YESNO"].format(name=NONE_SHOWN if c == "none" else c)
                conv = [{"role": "user", "content": [{"type": "image_pil", "image_pil": im}, {"type": "text", "text": text}]}]
                g = llm.chat([conv], sp_g, **kw)[0]
                gen = tok.apply_chat_template([{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": text}]}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
                n0 = len(g.prompt_token_ids); lp = {}
                for a_ in ("yes", "no"):
                    r = llm.generate([{"prompt": gen + ans(a_), "multi_modal_data": {"image": im}}], sp_s, use_tqdm=False)[0]
                    ids = list(r.prompt_token_ids); n_req += 1
                    if ids[:n0] != list(g.prompt_token_ids):
                        rec["prefix_mismatch"] += 1
                    if k < 2 and a_ == "yes":
                        rec["checks"].append(dict(seg=k, cand=c, chat_len=n0, full_len=len(ids), answer_ids=ids[n0:]))
                    vals = [list(d.values())[0].logprob if d else None for d in r.prompt_logprobs][n0:]
                    lp[a_] = sum(vals)
                m = max(lp.values()); Z = m + math.log(sum(math.exp(v - m) for v in lp.values()))
                fo.write(json.dumps(dict(clip=j["clip"], seg=j["seg"], t=j["t"], cand=c, greedy=g.outputs[0].text, lp_yes=lp["yes"], lp_no=lp["no"],
                                         p_yes=math.exp(lp["yes"] - Z)), ensure_ascii=False) + "\n")
                n_req += 1
            if k % 50 == 0:
                fo.flush(); print(name, k, len(jobs), round(time.monotonic() - t1, 1), flush=True)
        fo.close()
        rec.update(segs=len(jobs), requests=n_req, wall_s=round(time.monotonic() - t1, 1), ended=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        (rdir / "run.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        summ["runs"].append(rec); (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, json.dumps(rec, ensure_ascii=False), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
