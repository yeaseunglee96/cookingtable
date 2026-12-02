"""문맥 갈래(사전 등록 '추가 등록 2'): 2B가 한 번에 보는 장면 수(win)와 앞 창 라벨 넘겨주기(handoff)만 바꾼다. 나머지는 read_ek.py와 같다.

python read_ctx.py --manifest ek_manifest.json --arms arms_ctx.json --lora <ckpt_ep2> --out out/
arms_ctx.json: {"<arm>": {"model": "base"|"lora", "every": 3, "win": 8|32, "handoff": false|true}}
handoff: 같은 영상의 바로 앞 창에서 모델이 낸 라벨(최대 8행, 초·verb·object)을 지시문에 넣는다.
         영상마다 창을 차례로 읽어야 하므로, 모든 영상의 r번째 창을 한 묶음으로 r=0,1,2…순서대로 돌린다.
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
C = HERE / "c435"
sys.path.insert(0, str(C)); sys.path.insert(0, str(C / "day2_quant")); sys.path.insert(0, str(C / "day7_overlap_id")); sys.path.insert(0, str(C / "day8_gates"))
import vlm_read as vr  # noqa: E402
from read_gates import run  # noqa: E402

PROMPT = (C / "prompt_read.txt").read_text(encoding="utf-8")
ANCHOR = "For EVERY image return:"
assert ANCHOR in PROMPT


def windows(seconds, every, win):
    ts = list(range(0, seconds, every))
    return [(i, ts[i:i + win]) for i in range(0, len(ts), win)]


def conv(v, ts, every, prev=None):
    imgs = [vr.frame(v, t, 448) for t in ts]
    lay = "\n".join(f"Image {i + 1}: second {t}" for i, t in enumerate(ts))
    text = PROMPT.replace("{LAYOUT}", lay).replace("{EVERY}", str(every))
    if prev:
        lines = "\n".join(f"second {r['t']}: verb \"{r.get('verb', '')}\", object \"{r.get('object', '')}\"" for r in prev[-8:])
        text = text.replace(ANCHOR, "Earlier in this same video, just before these images, you labeled:\n" + lines +
                            "\nIf the same action continues, keep the same words; change them only when the frames show a new action or object.\n\n" + ANCHOR)
    return [{"role": "user", "content": [{"type": "image_pil", "image_pil": im} for im in imgs] + [{"type": "text", "text": text}]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--revision", default="15852e8c16360a2fea060d615a32b45270f8a8fc")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--lora", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    import torch
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    llm = LLM(model=a.model, revision=a.revision, max_model_len=16384, limit_mm_per_prompt={"image": 32}, gpu_memory_utilization=0.85,
              seed=0, max_num_seqs=128, enable_lora=True, max_lora_rank=16, max_loras=2)
    summ = dict(model_id=a.model, revision=a.revision, gpu=torch.cuda.get_device_name(0), load_s=round(time.monotonic() - t0, 1), runs={})
    man = json.loads(pathlib.Path(a.manifest).read_text(encoding="utf-8"))["clips"]
    arms = json.loads(pathlib.Path(a.arms).read_text(encoding="utf-8"))
    lr = LoRARequest("ep2", 1, str(pathlib.Path(a.lora).resolve()))
    for name, arm in arms.items():
        sp = SamplingParams(temperature=0, max_tokens=1024 * max(1, arm["win"] // 8))
        ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False, **({"lora_request": lr} if arm["model"] == "lora" else {}))
        wins = {v: windows(man[v]["seconds"], arm["every"], arm["win"]) for v in man}
        t1 = time.monotonic(); res_all, agg = [], dict(calls=0, first_pass_s=0.0, retry_s=0.0, failed_first=0, failed_final=0, id_shift=0)
        if not arm["handoff"]:
            jobs = [dict(clip=v, offset=x, ts=ts) for v in man for x, ts in wins[v]]
            res_all, agg = run(llm, sp, ck, jobs, [conv(j["clip"], j["ts"], arm["every"]) for j in jobs])
        else:
            prev = {v: [] for v in man}
            for r in range(max(len(w) for w in wins.values())):
                jobs = [dict(clip=v, offset=wins[v][r][0], ts=wins[v][r][1], round=r) for v in man if r < len(wins[v])]
                res, s = run(llm, sp, ck, jobs, [conv(j["clip"], j["ts"], arm["every"], prev[j["clip"]]) for j in jobs])
                for j, x in zip(jobs, res):
                    if x["ok"]:
                        prev[j["clip"]] = x["rows"]
                res_all += res
                for k in agg:
                    agg[k] += s[k]
        agg.update(wall_s=round(time.monotonic() - t1, 2), video_s=sum(man[v]["seconds"] for v in man), model=arm["model"], every=arm["every"],
                   win=arm["win"], handoff=arm["handoff"], clips=len(man))
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res_all) + "\n", encoding="utf-8")
        summ["runs"][name] = agg
        print(name, json.dumps(agg), flush=True)
        (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
