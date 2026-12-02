"""S15P31E109-345: S1(KTS) 구간마다 가운데 한 장만 실제 Luna로 읽어 초 단위 행위 타임라인을 복원한다.

s3_sim(오라클)에서 가장 좋았던 방식을 실제 판독으로 확인한다.
조건(--plans): seg_kts_18 · seg_kts_12(1fps CLIP KTS로 분당 18·12구간, 구간 가운데 초를 읽고 구간 전체를 채움),
              uniform_18(균등 간격 분당 18장, 가장 가까운 읽은 초로 채움 — 대조군).
판독: prompt_action_v4_sparse.txt(v4와 같은 정의, 프레임이 연속이 아님만 다름), 9장씩 순서대로, 매 호출 새 대화,
      대상 이름·직전 라벨 인계(run_v4.handoff). 목록 밖 동사가 나오면 그 단어를 알려 주고 1회 재요청(v4에서 같은 실수 반복).
결과: runs/s3-<plan>/<clip>/labels.json(복원한 초 단위 라벨, v4와 같은 형식) · reads.json(실제로 읽은 초).
평가: --eval 이면 v4 정답 여러 개(--golds)와 초 단위 일치율·동사 묶음 지속 전환 F1을 내고, 정답끼리(전체 판독 Luna끼리)와 비교.
실행: python s3_real.py --run-id r1   /   python s3_real.py --eval --run-id r1
"""
import argparse
import concurrent.futures
import hashlib
import itertools
import json
import pathlib

import numpy as np

from run import CFG, HERE, STOP, Chat, now
from run_v4 import VERBS, handoff, norm
from evaluate_v4 import keys
from s1_eval import kts, scores
from s3_sim import metrics

PROMPT = (HERE / "prompt_action_v4_sparse.txt").read_text(encoding="utf-8")
PROMPT_CTX = (HERE / "prompt_action_v4_sparse_ctx.txt").read_text(encoding="utf-8")
PLANS = {"seg_kts_18": ("seg", 18), "seg_kts_12": ("seg", 12), "uniform_18": ("uniform", 18),
         # 사후 추가(r1 결과): 낱장 판독이 같은 초 전체 판독보다 동사 일치율이 0.1~0.2 낮았다(움직임 방향을 못 봄).
         # 읽는 초마다 [t-1, t, t+1]을 가로 띠 한 장(칸 320px, 합계 960x180 안팎)으로 보여 주고 가운데만 라벨하게 한다.
         "seg_kts_18_ctx": ("seg", 18), "uniform_18_ctx": ("uniform", 18),
         # 사후 추가(s3_sim_adaptive_fps): 연속 판독은 유지하고 KTS(분당 6구간) 중 10초 이상 구간의 안쪽만
         # 3초 간격으로 읽는다(가장자리 2초는 1fps). 오라클에서 프레임 66%로 동사 묶음 0.937(균등 같은 비율 0.908).
         "adapt_kts6_l10_m2_s3": ("adapt", (6, 10, 2, 3))}


def strip(frames_dir: pathlib.Path, t: int, n: int) -> pathlib.Path:
    from PIL import Image, ImageDraw
    out = frames_dir.parent.parent / "cache_strips" / frames_dir.name / f"{t:05d}.jpg"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    tiles = []
    for s in (max(t - 1, 0), t, min(t + 1, n - 1)):
        im = Image.open(frames_dir / f"{float(s):08.2f}.jpg").convert("RGB")
        tiles.append(im.resize((320, round(im.height * 320 / im.width))))
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 3 + 8, h), (255, 255, 255))
    for i, im in enumerate(tiles):
        sheet.paste(im, (i * (w + 4), 0))
    ImageDraw.Draw(sheet).rectangle([w + 4, 0, 2 * w + 3, h - 1], outline=(255, 0, 0), width=3)  # 가운데 칸 표시
    sheet.save(out, quality=85)
    return out


def plan_reads(kind: str, budget: int, sig: dict, n: int) -> tuple[list[int], list[tuple[int, int]]]:
    """읽을 초와, 각 읽은 초가 채울 구간 [s, e)."""
    if kind == "adapt":
        from s3_sim_adaptive_fps import reads_for
        dens, min_len, margin, step = budget
        t1, e1 = sig["_e1"]
        cuts = [int(round(float(t1[i]))) for i in kts(e1[:n], max(1, round(dens * n / 60)))]
        reads = sorted(reads_for(n, cuts, min_len, margin, step))
        mids = [(a + b) / 2 for a, b in zip(reads, reads[1:])]
        edges = [0] + [int(np.floor(m)) + 1 for m in mids] + [n]  # 가장 가까운 읽은 초(같으면 앞쪽)
        return reads, list(zip(edges, edges[1:]))
    k = max(1, round(budget * n / 60))
    if kind == "uniform":
        reads = sorted(set(np.linspace(0, n - 1, k).round().astype(int).tolist()))
        mids = [(a + b) / 2 for a, b in zip(reads, reads[1:])]
        edges = [0] + [int(np.floor(m)) + 1 for m in mids] + [n]  # 가장 가까운 읽은 초(같으면 앞쪽)
        return reads, list(zip(edges, edges[1:]))
    t1, e1 = sig["_e1"]
    cuts = sorted({int(round(float(t1[i]))) for i in kts(e1, k - 1)} - {0})
    edges = [0] + [c for c in cuts if c < n] + [n]
    spans = list(zip(edges, edges[1:]))
    return [(s + e - 1) // 2 for s, e in spans], spans


def label_reads(clip: dict, reads: list[int], out: pathlib.Path, ctx: bool = False) -> tuple[list, list]:
    frames_dir = HERE / "cache_frames_1fps" / clip["clip_sha256"][:12]
    rows, receipts = [], []
    for i in range(0, len(reads), 9):
        part = reads[i:i + 9]
        if ctx:
            imgs = [strip(frames_dir, t, int(clip["duration_s"])) for t in part]
        else:
            imgs = [frames_dir / f"{float(t):08.2f}.jpg" for t in part]
        base = (handoff(rows) if rows else "") + (PROMPT_CTX if ctx else PROMPT).replace("{TIMESTAMPS}", json.dumps(part))
        prompt = base
        for attempt in range(2):
            value, rec = Chat(out / f"call{i // 9:03d}_try{attempt}").ask(prompt, imgs)
            receipts.append(rec)
            got = (value or {}).get("seconds", []) if isinstance(value, dict) else []
            bad = sorted({r.get("verb") for r in got if r.get("verb") not in VERBS} - {None})
            if [int(r.get("t", -1)) for r in got] == part and not bad:
                rows += [{"t": r["t"], "verb": r["verb"], "object": norm(r.get("object")), "desc": r.get("desc")} for r in got]
                break
            prompt = base + (f"\n\nYour previous answer used verbs that are not in VERBS: {bad}. Use only words from VERBS."
                             if bad else "\n\nYour previous answer did not match the timestamps. Return exactly these timestamps.")
        else:
            rows += [{"t": t, "verb": None, "object": "", "desc": None, "failed": True} for t in part]
    return rows, receipts


def one(plan: str, clip: dict, sig: dict, run_dir: pathlib.Path) -> dict:
    kind, budget = PLANS[plan]
    n = int(clip["duration_s"])
    reads, spans = plan_reads(kind, budget, sig, n)
    out = run_dir / clip["clip_sha256"][:12]
    out.mkdir(parents=True, exist_ok=True)
    rows, rec = label_reads(clip, reads, out, ctx=plan.endswith("_ctx"))
    by_t = {int(r["t"]): r for r in rows}
    filled = []
    for (s, e), t in zip(spans, reads):
        filled += [{**by_t[t], "t": float(x), "read_from": t} for x in range(s, e)]
    (out / "reads.json").write_text(json.dumps({"reads": reads, "spans": spans, "rows": rows}, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    (out / "labels.json").write_text(json.dumps(filled, ensure_ascii=False, indent=1), encoding="utf-8")
    tok = lambda k: sum(((r.get("usage") or {}).get(k) or 0) for r in rec)
    return {"plan": plan, "clip": clip["clip_sha256"][:12], "seconds": n, "reads": len(reads), "calls": len(rec),
            "failed_reads": sum(1 for r in rows if r.get("failed")), "input_tokens": tok("input_tokens"),
            "cached_input_tokens": tok("cached_input_tokens"), "output_tokens": tok("output_tokens"),
            "model_wait_s": round(sum(r["elapsed_s"] for r in rec), 1), "stopped_for_quota_or_auth": STOP.is_set()}


def evaluate(run_id: str, plans: list[str], golds: list[str]) -> None:
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    load = lambda r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                      for c in clips]
    gk = {g: {lv: [keys(x, lv) for x in load(g)] for lv in ("verb", "family")} for g in golds}
    trim = lambda k, ref: {lv: [a[:len(b)] for a, b in zip(k[lv], ref[lv])] for lv in k}
    res = {"golds": golds, "full_read_peers": {}, "plans": {}}
    for ga, gb in itertools.permutations(golds, 2):
        res["full_read_peers"][f"{gb}->{ga}"] = metrics(trim(gk[gb], gk[ga]), gk[ga])
    for plan in plans:
        r = f"s3-{plan}-{run_id}"
        pk = {lv: [keys(x, lv) for x in load(r)] for lv in ("verb", "family")}
        summ = json.loads((HERE / "runs" / r / "summary.json").read_text(encoding="utf-8"))
        res["plans"][plan] = {"vs_gold": {g: metrics(trim(pk, gk[g]), gk[g]) for g in golds},
                              "reads_per_min": sum(s["reads"] for s in summ) / (sum(s["seconds"] for s in summ) / 60),
                              "input_tokens": sum(s["input_tokens"] for s in summ),
                              "failed_reads": sum(s["failed_reads"] for s in summ)}
    mean = lambda ds, k: float(np.mean([d[k] for d in ds]))
    peers = list(res["full_read_peers"].values())
    print(f"full-read Luna peers   verb {mean(peers,'agree_verb'):.3f} fam {mean(peers,'agree_family'):.3f} "
          f"susF1 {mean(peers,'family_sustained_f1_2s'):.3f}  (reads 60/min)")
    for plan, v in res["plans"].items():
        ds = list(v["vs_gold"].values())
        print(f"{plan:14s} verb {mean(ds,'agree_verb'):.3f} fam {mean(ds,'agree_family'):.3f} "
              f"susF1 {mean(ds,'family_sustained_f1_2s'):.3f}  reads {v['reads_per_min']:.1f}/min  in {v['input_tokens']:,}")
    (HERE / "runs" / f"s3_real_eval_{run_id}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--plans", nargs="+", default=list(PLANS))
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--golds", nargs="+", default=["v4-a", "v4-c", "v4-d"])
    ap.add_argument("--lean", action="store_true", help="run.LEAN: 짧은 지시문·도구 끔·저장소 밖 실행")
    a = ap.parse_args()
    if a.lean:
        import run as run_mod
        run_mod.LEAN = True
    if a.eval:
        evaluate(a.run_id, a.plans, a.golds)
        return
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    sigs = {c["clip_sha256"]: scores(np.load(HERE / "cache_signals" / f"{c['clip_sha256'][:12]}.npz")) for c in clips}
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    run_dirs = {}
    for plan in a.plans:
        d = HERE / "runs" / f"s3-{plan}-{a.run_id}"
        d.mkdir(parents=True, exist_ok=False)
        (d / "config.json").write_text(json.dumps({**CFG, "plan": plan, "plan_def": PLANS[plan], "lean": a.lean, "started_at": now(),
            "prompt_sha256": sha(HERE / ("prompt_action_v4_sparse_ctx.txt" if plan.endswith("_ctx") else "prompt_action_v4_sparse.txt")), "s3_real_py_sha256": sha(pathlib.Path(__file__)),
            "signals": "cache_signals (s1_signals.py, CLIP ViT-B/32 4fps → 1fps 부분)"}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        run_dirs[plan] = d
    jobs = [(p, c) for p in a.plans for c in clips]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        done = list(pool.map(lambda j: one(j[0], j[1], sigs[j[1]["clip_sha256"]], run_dirs[j[0]]), jobs))
    for plan in a.plans:
        mine = [d for d in done if d["plan"] == plan]
        (run_dirs[plan] / "summary.json").write_text(json.dumps(mine, ensure_ascii=False, indent=1), encoding="utf-8")
        print(plan, "reads", sum(d["reads"] for d in mine), "calls", sum(d["calls"] for d in mine),
              "failed", sum(d["failed_reads"] for d in mine), "input", sum(d["input_tokens"] for d in mine))
    print("할당량·인증 오류로 정지" if STOP.is_set() else "끝")


if __name__ == "__main__":
    main()
