"""S15P31E109-345: 초 단위 행위 라벨 글만 Luna(lean, 사진 없음)에 넣어 쇼츠용 구간으로 묶는다(S4-LLM).

사람 라벨은 쓰지 않는다. 평가는 일관성으로만 한다(s4_rules와 같은 지표).
- 같은 판독 결과(--labels-run)에 묶기를 여러 번(--repeat) 돌린 일치도 = S4 자체의 흔들림
- 서로 다른 판독 결과에 각각 돌린 일치도 = 판독 + S4 전체의 흔들림
실행: python s4_llm.py --labels-run v4lb18-a --out s4llm-a1
      python s4_llm.py --eval s4llm-a1 s4llm-a2 s4llm-b1
"""
import argparse
import concurrent.futures
import hashlib
import itertools
import json
import pathlib
import random

import run as run_mod
from run import CFG, HERE, Chat, now
from evaluate import SEED, summary

PROMPT = (HERE / "prompt_s4_group_v1.txt").read_text(encoding="utf-8")


def log_text(rows: list) -> str:
    return "\n".join(f"{int(r['t'])} | {r.get('verb') or '-'} | {r.get('object') or '-'} | {(r.get('desc') or '').strip()}"
                     for r in rows)


def valid(value, duration: float):
    segs = (value or {}).get("segments") if isinstance(value, dict) else None
    if not segs:
        return None
    try:
        starts = [float(s["start_s"]) for s in segs]
    except (KeyError, TypeError, ValueError):
        return None
    if starts[0] != 0 or starts != sorted(starts) or len(set(starts)) != len(starts) or starts[-1] >= duration:
        return None
    return [{"start_s": float(s["start_s"]), "title": str(s.get("title", ""))} for s in segs]


def group(clip: dict, rows: list, out: pathlib.Path) -> dict:
    prompt = PROMPT.replace("{DURATION}", f"{int(clip['duration_s'])}").replace("{LOG}", log_text(rows))
    segs, recs = None, []
    for attempt in range(2):
        value, rec = Chat(out / f"try{attempt}").ask(prompt, [])
        recs.append(rec)
        segs = valid(value, clip["duration_s"])
        if segs:
            break
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in recs)
    return {"clip": clip["clip_sha256"][:12], "ok": segs is not None, "segments": len(segs or []), "calls": len(recs),
            "input_tokens": tok("input_tokens"), "cached_input_tokens": tok("cached_input_tokens"), "output_tokens": tok("output_tokens")}


def evaluate(runs: list[str]) -> None:
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    durations = [c["duration_s"] for c in clips]
    edges = {r: [[s["start_s"] for s in (json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "segments.json")
                                                    .read_text(encoding="utf-8")) or [])[1:]] for c in clips] for r in runs}
    minutes = sum(durations) / 60
    for r in runs:
        print(f"{r}: segments/min {sum(len(e) + 1 for e in edges[r]) / minutes:.2f}")
    out = {}
    for ra, rb in itertools.combinations(runs, 2):
        res = summary(list(zip(edges[rb], edges[ra])), durations, random.Random(SEED))
        out[f"{ra}~{rb}"] = res
        t = res["tol_2"]
        print(f"{ra}~{rb}: F1±2 {t['f1']:.3f} rand {t['random_f1_mean']:.3f} gain {t['gain_over_random']:+.3f} "
              f"ci {res['tol_2_bootstrap_95ci'][0]:.2f}-{res['tol_2_bootstrap_95ci'][1]:.2f}  F1±3 {res['tol_3']['f1']:.3f}")
    (HERE / "runs" / f"s4_llm_eval_{'_'.join(runs)}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels-run")
    ap.add_argument("--out")
    ap.add_argument("--eval", nargs="+")
    a = ap.parse_args()
    if a.eval:
        evaluate(a.eval)
        return
    run_mod.LEAN = True
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    run_dir = HERE / "runs" / a.out
    run_dir.mkdir(parents=True, exist_ok=False)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (run_dir / "config.json").write_text(json.dumps({**CFG, "lean": True, "labels_run": a.labels_run, "started_at": now(),
        "prompt_sha256": sha(HERE / "prompt_s4_group_v1.txt"), "s4_llm_py_sha256": sha(pathlib.Path(__file__))},
        ensure_ascii=False, indent=1), encoding="utf-8")
    load = lambda c: json.loads((HERE / "runs" / a.labels_run / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(clips)) as pool:
        summ = list(pool.map(lambda c: group(c, load(c), run_dir / c["clip_sha256"][:12]), clips))
    (run_dir / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(a.out, "ok", sum(s["ok"] for s in summ), "/", len(summ), "input", sum(s["input_tokens"] for s in summ),
          "segments", sum(s["segments"] for s in summ))


if __name__ == "__main__":
    main()
