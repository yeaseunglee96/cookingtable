"""판독 방식 시험 (S15P31E109-483, Codex 합의 설계 + 사용자 제안: 한 번에 넘기는 장 수). 2B BF16 하나로 같은 48구간을 다섯 방식으로 읽는다.

  A  원 지시문(prompt_read.txt), 3초 간격 8장 = 24초 창(2일차와 같음)
  B  사진별 판정 지시문(prompt_read_B.txt), 8장
  C  B 지시문, 4장 창 두 개(같은 24초를 12초씩)
  D  B 지시문, 32장 = 96초 창 한 번에(표본 24초를 품도록 앞 36초·뒤 36초)
  E  B 지시문, 64장 = 192초 창 한 번에(앞 84초·뒤 84초)
고정: 모델 리비전·BF16·448px·탐욕 생성·thinking 끔·형식 실패 시 1회 재시도. 출력 상한은 장 수에 맞춰 8장 1,024 / 32장 4,096 / 64장 8,192토큰.
채점은 표본 24초 안의 프레임만 쓴다(score.py).

  python day5_prompt/read_variants.py --out day5_prompt/runs/pod
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
import vlm_read as vr  # noqa: E402
from quant_read import parse  # noqa: E402

PROMPTS = {"orig": (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8"), "B": (HERE / "prompt_read_B.txt").read_text(encoding="utf-8")}
ARMS = {"A": ("orig", 8, [(0, 8)]), "B": ("B", 8, [(0, 8)]), "C": ("B", 8, [(0, 4), (4, 8)]), "D": ("B", 32, None), "E": ("B", 64, None)}
MAXNEW = {4: 1024, 8: 1024, 32: 4096, 64: 8192}


def conv(prompt, v, ts):
    imgs = [vr.frame(v, t, 448) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = prompt.replace("{LAYOUT}", lay).replace("{EVERY}", "3")
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def calls_for(arm, w):
    pk, k, parts = ARMS[arm]
    s = w["start"]
    if parts:  # 표본 24초를 8장으로 나눈 조각
        ts = list(range(s, s + 24, 3))
        return [(pk, ts[a:b]) for a, b in parts]
    pad = (k * 3 - 24) // 2
    return [(pk, list(range(s - pad, s - pad + k * 3, 3)))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--arms", default="A,B,C,D,E")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    sample = json.loads((HERE / "sample48.json").read_text(encoding="utf-8"))["windows"]
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=20480, limit_mm_per_prompt={"image": 64}, gpu_memory_utilization=0.85, seed=0, max_num_seqs=64)
    load_s = round(time.monotonic() - t0, 1)
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    summ = dict(model=a.model, revision=a.revision, load_s=load_s, arms={})
    for arm in a.arms.split(","):
        jobs = [(wi, ci, pk, ts) for wi, w in enumerate(sample) for ci, (pk, ts) in enumerate(calls_for(arm, w))]
        k = len(jobs[0][3])
        sp = SamplingParams(temperature=0, max_tokens=MAXNEW[k])
        convs = [conv(PROMPTS[pk], sample[wi]["clip"], ts) for wi, ci, pk, ts in jobs]
        t = time.monotonic(); outs = llm.chat(convs, sp, **ck); first = time.monotonic() - t
        res, bad = [], []
        for j, ((wi, ci, pk, ts), o) in enumerate(zip(jobs, outs)):
            ok, rows = parse(o.outputs[0].text, ts)
            res.append(dict(win=wi, part=ci, ts=ts, ok=ok, rows=rows, out_tokens=len(o.outputs[0].token_ids), in_tokens=len(o.prompt_token_ids),
                            hit_max=len(o.outputs[0].token_ids) >= MAXNEW[k], text=None if ok else o.outputs[0].text[:1500]))
            if not ok:
                bad.append(j)
        retry = 0.0
        if bad:
            t = time.monotonic(); outs2 = llm.chat([convs[j] for j in bad], sp, **ck); retry = time.monotonic() - t
            for j, o in zip(bad, outs2):
                ok, rows = parse(o.outputs[0].text, jobs[j][3])
                res[j].update(retried=True, ok=ok)
                if ok:
                    res[j].update(rows=rows, text=None)
        (out / f"{arm}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
        summ["arms"][arm] = dict(calls=len(jobs), images_per_call=k, first_pass_s=round(first, 2), retry_s=round(retry, 2),
                                 failed_first=len(bad), failed_final=sum(not r["ok"] for r in res), hit_max=sum(r["hit_max"] for r in res),
                                 in_tokens_mean=round(sum(r["in_tokens"] for r in res) / len(res)))
        print(arm, json.dumps(summ["arms"][arm]), flush=True)
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
