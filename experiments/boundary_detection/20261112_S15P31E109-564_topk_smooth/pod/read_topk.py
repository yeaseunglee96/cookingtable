"""마디 1-아: 방식 (다)의 고르기 단계에서 영상 목록의 이름마다 확률을 잰다. Runpod Pod 안에서 실행. 정의는 ../PREREG.md 2·3절.

python read_topk.py --model <합친 모델> --ds locked=<jobs.json>,<frames>,<lists.json> --ds ek11=<jobs.json>,<frames>,<lists.json> --out <출력 폴더>

자료마다(35클립 → 11편) 실행 시작 전 llm.reset_prefix_cache() 한 번 → 구간마다 차례로:
  (1) greedy : 1-바 read_seq.py의 pick_nc와 같은 요청(PICK_ING, 1280 1장, 목록 = 1-바 r1 lists.json["nc"])을 llm.chat으로 하나 보낸다.
               답 글자를 1-바 r1 pick_nc와 견주어 (다)를 그대로 다시 냈는지 확인한다.
  (2) score  : 같은 요청에 후보 답 하나씩을 붙여(teacher forcing) 답 글자의 로그 확률을 잰다. 후보 = 목록의 이름 + "none" + "other".
               후보 답 글자 = '{"object": "<이름>"}' + 끝 토큰 '<|im_end|>'. 생성 프롬프트(생각 끔) 뒤의 모든 토큰 로그 확률을 더한다.
               요청은 llm.generate([요청 하나], max_tokens=1, prompt_logprobs=0)로 하나씩 보낸다.
  모든 요청은 하나씩 차례로 보낸다(동시 요청 1). 엔진 설정은 1-바와 같다.
출력: <out>/<ds>/{greedy,score}.jsonl, run.json ; <out>/summary.json
"""
import argparse, json, math, pathlib, time

HERE = pathlib.Path(__file__).resolve().parent
END = "<|im_end|>"


def answer(name):
    return json.dumps({"object": name}, ensure_ascii=False) + END


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--ds", action="append", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="자료마다 앞 구간 몇 개만(시험용). 0이면 전부")
    a = ap.parse_args()
    PR = json.loads((HERE / "prompts_seq.json").read_text(encoding="utf-8"))
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)

    from PIL import Image
    from vllm import LLM, SamplingParams
    import torch, vllm
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=None, max_model_len=8192, limit_mm_per_prompt={"image": 25}, gpu_memory_utilization=0.9, seed=0, max_num_seqs=32, tensor_parallel_size=1)
    tok = llm.get_tokenizer()
    summ = dict(model=a.model, gpu=torch.cuda.get_device_name(0), vllm=vllm.__version__, load_s=round(time.monotonic() - t0, 1), runs=[])
    sp_g = SamplingParams(temperature=0, max_tokens=64)
    sp_s = SamplingParams(temperature=0, max_tokens=1, prompt_logprobs=0)
    kw = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)

    for s in a.ds:
        name, rest = s.split("=", 1); jp, fp, lp = rest.split(",", 2)
        J = json.loads(pathlib.Path(jp).read_text(encoding="utf-8")); FR = pathlib.Path(fp)
        LISTS = json.loads(pathlib.Path(lp).read_text(encoding="utf-8"))["nc"]
        rdir = out / name
        if (rdir / "run.json").exists():
            print("건너뜀(이미 있음)", name, flush=True); continue
        rdir.mkdir(parents=True, exist_ok=True)
        rec = dict(ds=name, started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), checks=[])
        try:
            llm.reset_prefix_cache(); rec["prefix_cache_reset"] = True
        except Exception as e:  # noqa: BLE001
            rec["prefix_cache_reset"] = f"실패: {e!r}"[:200]
        jobs = J["jobs"][: a.limit] if a.limit else J["jobs"]
        fg = open(rdir / "greedy.jsonl", "w", encoding="utf-8"); fs = open(rdir / "score.jsonl", "w", encoding="utf-8")
        t1 = time.monotonic(); n_score = 0
        for k, j in enumerate(jobs):
            im = Image.open(FR / "1280" / j["clip"] / f"{j['t']:05d}.jpg").convert("RGB")
            text = PR["PICK_ING"].format(items=", ".join(LISTS[j["clip"]]))
            conv = [{"role": "user", "content": [{"type": "image_pil", "image_pil": im}, {"type": "text", "text": text}]}]
            g = llm.chat([conv], sp_g, **kw)[0]
            fg.write(json.dumps(dict(j, text=g.outputs[0].text, in_tokens=len(g.prompt_token_ids), out_tokens=len(g.outputs[0].token_ids)), ensure_ascii=False) + "\n")
            # 생성 프롬프트 글자: vLLM 토크나이저의 대화 틀(생각 끔). 이미지 자리는 틀이 넣는 자리표시 글자를 그대로 쓴다.
            gen = tok.apply_chat_template([{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": text}]}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
            cands = list(dict.fromkeys(list(LISTS[j["clip"]]) + ["none", "other"]))
            sc = {}
            for c in cands:
                r = llm.generate([{"prompt": gen + answer(c), "multi_modal_data": {"image": im}}], sp_s, use_tqdm=False)[0]
                ids = list(r.prompt_token_ids); n_score += 1
                n0 = len(g.prompt_token_ids)
                # 확인: 이 요청의 앞부분(생성 프롬프트)이 llm.chat 요청의 토큰과 같은가. 다르면 그 요청은 잘못 잰 것으로 센다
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
                fg.flush(); fs.flush(); print(name, k, len(jobs), round(time.monotonic() - t1, 1), flush=True)
        fg.close(); fs.close()
        rec.update(segs=len(jobs), score_calls=n_score, wall_s=round(time.monotonic() - t1, 1), ended=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        (rdir / "run.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        summ["runs"].append(rec); (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, json.dumps(rec, ensure_ascii=False), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
