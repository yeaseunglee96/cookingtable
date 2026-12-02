"""사진 번호 규칙을 고친 겹쳐 읽기 판독 (S15P31E109-483, preregistration.md). 2B BF16으로 A·C·O를 두 표본에서 읽는다.

  python day7_overlap_id/read_overlap_id.py --out day7_overlap_id/runs/pod
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
import vlm_read as vr  # noqa: E402
from quant_read import parse  # noqa: E402

PROMPTS = {"orig": (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8"),
           "B2": (HERE / "prompt_read_B2.txt").read_text(encoding="utf-8")}
ARMS = {"A": ("orig", [(0, 8)]), "C": ("B2", [(0, 4), (4, 8)]), "O": ("B2", [(0, 4), (2, 6), (4, 8)])}
SAMPLES = {"new25": HERE / "sample_new.json", "repl48": HERE.parent / "day6_overlap/sample48.json"}


def parse_id(text, ts):
    """등록한 번호 규칙: 원래 파서로 읽고, 실패했을 때 id가 정확히 0..n-1이고 행 수·visibility가 맞으면 1씩 밀어 받는다."""
    ok, rows = parse(text, ts)
    if ok:
        return ok, rows, False
    try:
        v = vr.first_json(text)
    except Exception:
        return ok, rows, False
    fr = v.get("frames") if isinstance(v, dict) else None
    if not isinstance(fr, list) or not all(isinstance(r, dict) for r in fr):
        return ok, rows, False
    ids = [r.get("id") for r in fr]
    if all(isinstance(i, int) for i in ids) and sorted(ids) == list(range(len(ts))) and len(fr) == len(ts):
        ok2, rows2 = parse(json.dumps({"frames": [dict(r, id=r["id"] + 1) for r in fr]}), ts)
        if ok2:
            return ok2, rows2, True
    return ok, rows, False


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
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0, max_num_seqs=128)
    load_s = round(time.monotonic() - t0, 1)
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    sp = SamplingParams(temperature=0, max_tokens=1024)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    summ = dict(model=a.model, revision=a.revision, load_s=load_s, runs={})
    for sname, spath in SAMPLES.items():
        sample = json.loads(spath.read_text(encoding="utf-8"))["windows"]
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
                ok, rows, sh = parse_id(o.outputs[0].text, ts)
                res.append(dict(win=wi, part=ci, offset=x, ts=ts, ok=ok, id_shift=sh, rows=rows, text=None if ok else o.outputs[0].text[:1500]))
                if not ok:
                    bad.append(j)
            retry = 0.0
            if bad:
                t = time.monotonic(); outs2 = llm.chat([convs[j] for j in bad], sp, **ck); retry = time.monotonic() - t
                for j, o in zip(bad, outs2):
                    ok, rows, sh = parse_id(o.outputs[0].text, jobs[j][3])
                    res[j].update(retried=True, ok=ok, id_shift=sh)
                    if ok:
                        res[j].update(rows=rows, text=None)
            (out / f"{sname}_{arm}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
            summ["runs"][f"{sname}_{arm}"] = dict(calls=len(jobs), first_pass_s=round(first, 2), retry_s=round(retry, 2), failed_first=len(bad),
                                                  failed_final=sum(not r["ok"] for r in res), id_shift=sum(r["id_shift"] for r in res))
            print(sname, arm, json.dumps(summ["runs"][f"{sname}_{arm}"]), flush=True)
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
