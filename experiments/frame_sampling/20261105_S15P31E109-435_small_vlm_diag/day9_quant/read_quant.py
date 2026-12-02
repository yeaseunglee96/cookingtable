"""9일차 양자화 비교 판독 (S15P31E109-483, preregistration.md). 한 모델을 적재해 표본 13편을 연속 A로 두 번 읽는다.

연속 A = day8 T3/T5와 같은 규칙: 원래 지시문(prompt_read.txt), 3초 사진 8장 창을 24초씩 이어 붙임, 448px, 탐욕 생성,
thinking 끔, 출력 상한 1,024, 형식 실패 시 1회 재시도, parse_id(0부터 매긴 번호만 계약대로 보정). 원문 전부 저장.
r1·r2는 같은 순서·같은 묶음(전체 창을 한 번에 넣음). 이어서 '영상 한 편' 지연: 앞 3편을 한 편씩 따로 넣어 완료 시간을 잰다.

  python day9_quant/read_quant.py --model Qwen/Qwen3.5-2B --revision <sha> --tag 2b_bf16 --out day9_quant/runs/pod
"""
import argparse, json, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "day2_quant"))
sys.path.insert(0, str(HERE.parent / "day7_overlap_id"))
sys.path.insert(0, str(HERE.parent / "day8_gates"))
from read_overlap_id import conv  # noqa: E402
from read_gates import run, windows_cont  # noqa: E402

PROMPT = (HERE.parent / "prompt_read.txt").read_text(encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--max-num-seqs", type=int, default=128)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from vllm import LLM, SamplingParams
    S = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    man = json.loads((HERE.parent / "day8_gates/frames_manifest_dev.json").read_text(encoding="utf-8"))["clips"]
    t0 = time.monotonic()
    kw = dict(model=a.model, max_model_len=4096, limit_mm_per_prompt={"image": 8}, gpu_memory_utilization=0.85, seed=0, max_num_seqs=a.max_num_seqs)
    if a.revision:
        kw["revision"] = a.revision
    llm = LLM(**kw)
    summ = dict(model=a.model, revision=a.revision, tag=a.tag, max_num_seqs=a.max_num_seqs, load_s=round(time.monotonic() - t0, 1), runs={})
    ck = dict(chat_template_kwargs={"enable_thinking": False}, use_tqdm=False)
    sp = SamplingParams(temperature=0, max_tokens=1024)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    jobs = [dict(clip=v, offset=x, ts=ts) for v in S["clips"] for x, ts in windows_cont(man[v]["seconds"], "A")]
    convs = [conv(PROMPT, j["clip"], j["ts"]) for j in jobs]
    llm.chat([convs[0]], sp, **ck)  # 예열 1회(결과 미사용)
    for rep in ("r1", "r2"):
        res, s = run(llm, sp, ck, jobs, convs)
        s["out_tokens_mean"] = round(sum(r["ntok"] for r in res) / len(res), 1)
        s["video_s"] = S["seconds"]
        (out / f"{a.tag}_{rep}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in res) + "\n", encoding="utf-8")
        summ["runs"][rep] = s
        print(a.tag, rep, json.dumps(s), flush=True)
    one = []
    for v in S["clips"][:3]:
        idx = [i for i, j in enumerate(jobs) if j["clip"] == v]
        t = time.monotonic(); llm.chat([convs[i] for i in idx], sp, **ck)
        one.append(dict(clip=v, video_s=man[v]["seconds"], windows=len(idx), wall_s=round(time.monotonic() - t, 2)))
    summ["single_video"] = one
    (out / f"{a.tag}_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
