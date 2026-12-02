"""등록 H: 판독하면서 장면마다 대상 이름 첫 토큰의 상위 20개 로그 확률을 저장한다(학습 없음). 조사 2차 11.3절.

python read_lp.py --manifest ek_manifest.json --lora <어댑터> --arm a0f_lp --out out/read_a0f_lp [--every 3 --width 448]
- 지시문·창(3초 8장, 겹침 없음)·해상도는 499 read_ek.py와 같다. temperature 0, logprobs=20.
- 답 텍스트에서 '"object": "' 뒤 첫 토큰의 위치를 찾아, 그 자리의 상위 20개 후보(문자열, 로그 확률)를 frame 순서대로 저장한다.
- 결과 jsonl 한 줄 = 창 하나: clip, ts, text, ok(JSON 형식), obj_top[i] = [[토큰, logp], ...].
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
C = HERE / "c435"
sys.path.insert(0, str(C))
import vlm_read as vr  # noqa: E402

PROMPT = (C / "prompt_read.txt").read_text(encoding="utf-8")
KEY = '"object": "'


def windows(seconds, every):
    ts = list(range(0, seconds, every))
    return [ts[i:i + 8] for i in range(0, len(ts), 8)]


def conv(v, ts, every, width):
    imgs = [vr.frame(v, t, width) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(every))
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def obj_tops(out, tok):
    ids = list(out.token_ids)
    pieces = [tok.decode([i]) for i in ids]
    starts, pos = [], 0
    for p in pieces:
        starts.append(pos); pos += len(p)
    text = "".join(pieces)
    res, k = [], 0
    while True:
        k = text.find(KEY, k)
        if k < 0:
            break
        end = k + len(KEY)
        j = next((n for n, s in enumerate(starts) if s >= end), None)
        # 1차 실행 버그 수정: 토큰 경계가 문자열과 어긋나 여는 따옴표 토큰(' "')을 잡는 일이 있었다(538/6200). 따옴표·공백뿐인 토큰은 건너뛴다.
        while j is not None and j < len(pieces) and pieces[j].strip() in ('"', ''):
            j += 1
        if j is None or j >= len(out.logprobs):
            break
        lp = out.logprobs[j]
        res.append(sorted(([(x.decoded_token if x.decoded_token is not None else tok.decode([tid])), float(x.logprob)] for tid, x in lp.items()), key=lambda z: -z[1]))
        k = end
    return text, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--lora", required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--width", type=int, default=448)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=128, enable_lora=True, max_lora_rank=16, max_loras=2, max_logprobs=20)
    tok = llm.get_tokenizer()
    sp = SamplingParams(temperature=0, max_tokens=1024, logprobs=20)
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    lr = LoRARequest("a", 1, str(pathlib.Path(a.lora).resolve()))
    jobs = [dict(clip=v, ts=ts) for v in man for ts in windows(man[v]["seconds"], a.every)]
    convs = [conv(j["clip"], j["ts"], a.every, a.width) for j in jobs]
    t1 = time.monotonic()
    outs = llm.chat(convs, sp, lora_request=lr, chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    rows, ok_n = [], 0
    for j, o in zip(jobs, outs):
        text, tops = obj_tops(o.outputs[0], tok)
        try:
            ok = vr.valid(vr.first_json(text), list(range(1, len(j["ts"]) + 1))) and len(tops) == len(j["ts"])
        except Exception:
            ok = False
        ok_n += ok
        rows.append(dict(j, text=text, ok=bool(ok), obj_top=tops))
    (out / f"{a.arm}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    summ = dict(arm=a.arm, lora=a.lora, every=a.every, width=a.width, windows=len(rows), ok=ok_n, load_s=round(t1 - t0, 1), gen_s=round(time.monotonic() - t1, 1))
    (out / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ), flush=True)


if __name__ == "__main__":
    main()
