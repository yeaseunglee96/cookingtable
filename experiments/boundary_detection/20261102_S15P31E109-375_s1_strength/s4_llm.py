"""S15P31E109-375 S4-LLM: Luna 1fps 라벨(글)만 Luna에게 다시 주고 세 층 경계를 받는다. 이미지 없음.

입력: 같은 라벨이 이어지는 초를 묶은 줄 "a-b: verb object | 설명"(라벨 kind: b120f 기본)
출력: {"boundaries": [{"t": 초, "level": 1|2|3}]}  1 = 큰 조리 단계(쇼츠·블로그 단위), 2 = 다루는 대상·하위 작업, 3 = 손동작 바뀜
실행: python s4_llm.py --split dev --kind b120f
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import lab

sys.path.insert(0, str(lab.B / "20261101_S15P31E109-369_ek100_luna_seg"))
import evaluate_runs as ev  # noqa: E402
import run_luna as rl  # noqa: E402

PROMPT = """Below is a second-by-second log of what a person's hands do in a first-person kitchen video ({dur} seconds).
Each line is "start-end: verb object | short description" (seconds, inclusive).

Mark the moments where a new segment starts, at three levels:
- level 1: a new cooking STEP (e.g. from washing vegetables to chopping them, from chopping to frying, to plating, to cleaning up).
- level 2: a new sub-task or the person switches to a different main object/ingredient/tool within a step.
- level 3: a new hand action within the same sub-task (e.g. stop cutting, pick up a knife, put down a bowl, open a drawer).
A level-1 moment is also a level-2 and level-3 moment; list it once with its highest level (smallest number).
Use the log only. Be precise about the second where the new segment starts.

Log:
{log}

Reply with JSON only: {{"boundaries": [{{"t": <second>, "level": <1|2|3>}}, ...]}}"""


def log_text(vid, n, kind):
    rows = ev.dense(lab.luna_rows(vid, kind), n)
    out, start = [], 0
    key = lambda r: (r.get("verb"), r.get("object"))  # noqa: E731
    for i in range(1, n + 1):
        if i == n or key(rows[i]) != key(rows[start]):
            r = rows[start]
            out.append(f"{start}-{i - 1}: {r.get('verb') or 'none'} {r.get('object') or ''} | {(r.get('desc') or '')[:90]}")
            start = i
    return "\n".join(out)


def run_video(vid, x, run_dir, kind):
    p = run_dir / vid / "s4.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    n = len(lab.emb("ViT-B-16_laion2b_s34b_b88k", vid))
    prompt = PROMPT.format(dur=n, log=log_text(vid, n, kind))
    val, rec = None, None
    for attempt in range(2):
        val, rec = rl.ask(run_dir / vid / f"call_try{attempt}", prompt, [])
        if val and isinstance(val.get("boundaries"), list):
            break
    b = [dict(t=float(r["t"]), level=int(r.get("level", 3))) for r in (val or {}).get("boundaries", [])
         if isinstance(r, dict) and isinstance(r.get("t"), (int, float))]
    out = dict(boundaries=b, usage=rec.get("usage"), elapsed_s=rec["elapsed_s"], ok=bool(val))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--kind", default="b120f")
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    data = lab.dataset(a.split)
    run_dir = lab.HERE / "runs" / f"s4llm_{a.kind}"
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        res = dict(zip(data, ex.map(lambda v: run_video(v, data[v], run_dir, a.kind), data)))
    mins = sum(x["duration"] for x in data.values()) / 60
    tot = {k: sum((r["usage"] or {}).get(k, 0) or 0 for r in res.values()) for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
    tot.update(videos=len(res), failed=sum(not r["ok"] for r in res.values()), input_per_min=round(tot["input_tokens"] / mins),
               wall_s=round(time.time() - t0), levels={lv: sum(sum(b["level"] == lv for b in r["boundaries"]) for r in res.values()) for lv in (1, 2, 3)})
    (run_dir / f"summary_{a.split}.json").write_text(json.dumps(tot, indent=1), encoding="utf-8")
    print(json.dumps(tot))


if __name__ == "__main__":
    main()
