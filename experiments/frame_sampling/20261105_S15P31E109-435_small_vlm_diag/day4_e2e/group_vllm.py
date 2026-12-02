"""서버 묶기: 판독한 모델 자신이 텍스트만으로 레시피 단계를 묶는다(외부 API 없음) (S15P31E109-480).

  python group_vllm.py --model Qwen/Qwen3.5-2B --revision <sha> --reader 2b_bf16 --prompts group_prompts.json --out runs/group_server/2b_bf16

지시문은 group.py prompts가 만든 것(402 prompt_recipe.txt와 같음). 탐욕 생성, thinking 끔, 출력 상한 4,096토큰.
1) 지연: 클립을 하나씩 차례로 묶는다(클립당 시간). 2) 결과 JSON이 틀리면 한 번 더 묻는다.
정리 규칙(clean)은 402 dense.py와 같다(여기서는 원문 그대로 저장하고 채점 때 group.py가 정리).
"""
import argparse, json, pathlib, re, time


def first_json(text):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = (m.group(1) if m else text).strip()
    mm = re.search(r"\{.*\}", body, re.S)
    if not mm:
        return None
    try:
        return json.loads(mm.group(0))
    except json.JSONDecodeError:
        return None


def clean(steps, n):
    rows = sorted([s for s in steps if isinstance(s, dict) and "start" in s], key=lambda s: float(s["start"]))
    out = []
    for s in rows:
        try:
            a = int(round(float(s["start"])))
        except (TypeError, ValueError):
            continue
        if a < 0 or a >= n or (out and a <= out[-1]["start"]):
            continue
        out.append(dict(start=a, step=str(s.get("step", ""))))
    if not out or out[0]["start"] != 0:
        out.insert(0, dict(start=0, step=out[0]["step"] if out else ""))
    for i, s in enumerate(out):
        s["end"] = out[i + 1]["start"] if i + 1 < len(out) else n
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", default=None)
    ap.add_argument("--reader", required=True)
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-num-seqs", type=int, default=32)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    P = {k: v for k, v in json.loads(pathlib.Path(a.prompts).read_text(encoding="utf-8")).items() if v["reader"] == a.reader}
    t0 = time.monotonic()
    kw = dict(model=a.model, max_model_len=16384, gpu_memory_utilization=0.85, seed=0, max_num_seqs=a.max_num_seqs, limit_mm_per_prompt={"image": 0})
    if a.revision:
        kw["revision"] = a.revision
    llm = LLM(**kw)
    load_s = round(time.monotonic() - t0, 1)
    sp = SamplingParams(temperature=0, max_tokens=4096)
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    out = pathlib.Path(a.out)
    summ = dict(model=a.model, revision=a.revision, reader=a.reader, load_s=load_s, clips={})
    for key, p in P.items():
        calls, value = [], None
        for attempt in range(2):
            t = time.monotonic()
            o = llm.chat([[{"role": "user", "content": p["prompt"]}]], sp, **ck)[0]
            el = round(time.monotonic() - t, 2)
            value = first_json(o.outputs[0].text)
            calls.append(dict(attempt=attempt, elapsed_s=el, in_tokens=len(o.prompt_token_ids), out_tokens=len(o.outputs[0].token_ids),
                              ok=isinstance(value, dict) and bool(value.get("steps"))))
            if calls[-1]["ok"]:
                break
        steps = clean((value or {}).get("steps", []) if isinstance(value, dict) else [], p["n"])
        d = out / p["clip"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "steps.json").write_text(json.dumps(dict(clip=p["clip"], reader=a.reader, grouper=a.model, n=p["n"], steps=steps,
                                                       ok=calls[-1]["ok"], calls=calls, raw=o.outputs[0].text[:4000]), ensure_ascii=False, indent=1), encoding="utf-8")
        summ["clips"][p["clip"]] = dict(steps=len(steps), calls=len(calls), wait_s=round(sum(c["elapsed_s"] for c in calls), 2), ok=calls[-1]["ok"])
        print(p["clip"], json.dumps(summ["clips"][p["clip"]]), flush=True)
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
