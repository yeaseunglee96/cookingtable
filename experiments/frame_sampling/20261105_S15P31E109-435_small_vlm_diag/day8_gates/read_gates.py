"""T1 반복 + T3 연속 출력(=T5 학습 전 기준선) 판독 (S15P31E109-494, preregistration.md). 2B BF16, vLLM.

T1: day6 48구간에서 A(원래 지시문·8장)·O(B2 지시문·4장 3개 겹침)를 4번씩 읽는다.
    r1·r2는 같은 순서(같은 묶음), r3·r4는 정해 둔 seed로 순서를 섞는다(묶음 구성만 바뀜).
T3/T5: dev 분할(t4/split_lock.json) 전체 클립을 처음부터 끝까지 3초 사진으로 읽는다.
    A_cont: 8장 창을 24초씩 이어 붙임. O_cont: 4장 창을 2장(6초)씩 밀며 읽음. 원래 순서 1회.
모든 호출의 원문(text)을 저장한다(T2 계약: 원문 보존).

  python day8_gates/read_gates.py --out day8_gates/runs/pod
"""
import argparse, json, pathlib, random, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
import vlm_read as vr  # noqa: E402
from read_overlap_id import parse_id, conv  # noqa: E402

PROMPTS = {"A": (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8"),
           "O": (HERE.parent / "day7_overlap_id/prompt_read_B2.txt").read_text(encoding="utf-8")}


def windows_cont(seconds, arm):
    ts = list(range(0, seconds, 3))
    if arm == "A":
        return [(i, ts[i:i + 8]) for i in range(0, len(ts), 8)]
    out = []
    i = 0
    while True:
        out.append((i, ts[i:i + 4]))
        if i + 4 >= len(ts):
            break
        i += 2
    return out


def run(llm, sp, ck, jobs, convs):
    t = time.monotonic(); outs = llm.chat(convs, sp, **ck); first = time.monotonic() - t
    res, bad = [], []
    for j, (meta, o) in enumerate(zip(jobs, outs)):
        txt = o.outputs[0].text
        ok, rows, sh = parse_id(txt, meta["ts"])
        res.append(dict(meta, ok=ok, id_shift=sh, rows=rows, text=txt, ntok=len(o.outputs[0].token_ids)))
        if not ok:
            bad.append(j)
    retry = 0.0
    if bad:
        t = time.monotonic(); outs2 = llm.chat([convs[j] for j in bad], sp, **ck); retry = time.monotonic() - t
        for j, o in zip(bad, outs2):
            txt = o.outputs[0].text
            ok, rows, sh = parse_id(txt, jobs[j]["ts"])
            res[j].update(retried=True, ok=ok, id_shift=sh, retry_text=txt)
            if ok:
                res[j]["rows"] = rows
    return res, dict(calls=len(jobs), first_pass_s=round(first, 2), retry_s=round(retry, 2), failed_first=len(bad),
                     failed_final=sum(not r["ok"] for r in res), id_shift=sum(r["id_shift"] for r in res))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0, max_num_seqs=128)
    summ = dict(model=a.model, revision=a.revision, load_s=round(time.monotonic() - t0, 1), runs={})
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    sp = SamplingParams(temperature=0, max_tokens=1024)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    save = lambda name, res, s: ((out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8"),
                                 summ["runs"].__setitem__(name, s), print(name, json.dumps(s), flush=True),
                                 (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8"))
    # T1
    S = json.loads((HERE.parent / "day6_overlap/sample48.json").read_text(encoding="utf-8"))["windows"]
    parts = {"A": [(0, 8)], "O": [(0, 4), (2, 6), (4, 8)]}
    for arm in ("A", "O"):
        jobs = []
        for wi, w in enumerate(S):
            ts = list(range(w["start"], w["start"] + 24, 3))
            for ci, (x, y) in enumerate(parts[arm]):
                jobs.append(dict(win=wi, part=ci, offset=x, ts=ts[x:y]))
        convs = [conv(PROMPTS[arm], S[j["win"]]["clip"], j["ts"]) for j in jobs]
        for rep, seed in (("r1", None), ("r2", None), ("r3", 1), ("r4", 2)):
            order = list(range(len(jobs)))
            if seed is not None:
                random.Random(seed).shuffle(order)
            res, s = run(llm, sp, ck, [jobs[i] for i in order], [convs[i] for i in order])
            back = [None] * len(jobs)
            for k, i in enumerate(order):
                back[i] = res[k]
            s["order_seed"] = seed
            save(f"t1_{arm}_{rep}", back, s)
    # T3/T5
    lock = json.loads((HERE / "t4/split_lock.json").read_text(encoding="utf-8"))
    man = json.loads((HERE / "frames_manifest_dev.json").read_text(encoding="utf-8"))["clips"]
    for arm in ("A", "O"):
        jobs = []
        for v in list(man):
            for x, ts in windows_cont(man[v]["seconds"], arm):
                jobs.append(dict(clip=v, offset=x, ts=ts))
        convs = [conv(PROMPTS[arm], j["clip"], j["ts"]) for j in jobs]
        res, s = run(llm, sp, ck, jobs, convs)
        s["video_s"] = sum(man[v]["seconds"] for v in list(man))
        save(f"t3_{arm}_cont", res, s)


if __name__ == "__main__":
    main()
