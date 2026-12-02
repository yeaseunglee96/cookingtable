"""4장 창 겹쳐 읽기 판독 (S15P31E109-483, preregistration.md). 2B BF16으로 A·C·O를 읽는다.

  python day6_overlap/read_overlap.py --out day6_overlap/runs/pod
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
import vlm_read as vr  # noqa: E402
from quant_read import parse  # noqa: E402

PROMPTS = {"orig": (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8"),
           "B": (HERE.parent / "day5_prompt/prompt_read_B.txt").read_text(encoding="utf-8")}
ARMS = {"A": ("orig", [(0, 8)]), "C": ("B", [(0, 4), (4, 8)]), "O": ("B", [(0, 4), (2, 6), (4, 8)])}


def conv(prompt, v, ts):
    imgs = [vr.frame(v, t, 448) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = prompt.replace("{LAYOUT}", lay).replace("{EVERY}", "3")
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    sample = json.loads((HERE / "sample48.json").read_text(encoding="utf-8"))["windows"]
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0, max_num_seqs=128)
    load_s = round(time.monotonic() - t0, 1)
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    sp = SamplingParams(temperature=0, max_tokens=1024)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    summ = dict(model=a.model, revision=a.revision, load_s=load_s, arms={})
    for arm, (pk, parts) in ARMS.items():
        jobs = []
        for wi, w in enumerate(sample):
            ts = list(range(w["start"], w["start"] + 24, 3))
            for ci, (x, y) in enumerate(parts):
                jobs.append((wi, ci, x, ts[x:y]))
        convs = [conv(PROMPTS[pk], sample[wi]["clip"], ts) for wi, ci, x, ts in jobs]
        t = time.monotonic(); outs = llm.chat(convs, sp, **ck); first = time.monotonic() - t
        res, bad = [], []
        for j, ((wi, ci, x, ts), o) in enumerate(zip(jobs, outs)):
            ok, rows = parse(o.outputs[0].text, ts)
            res.append(dict(win=wi, part=ci, offset=x, ts=ts, ok=ok, rows=rows, text=None if ok else o.outputs[0].text[:1500]))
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
        summ["arms"][arm] = dict(calls=len(jobs), first_pass_s=round(first, 2), retry_s=round(retry, 2), failed_first=len(bad),
                                 failed_final=sum(not r["ok"] for r in res))
        print(arm, json.dumps(summ["arms"][arm]), flush=True)
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
