"""S15P31E109-406: 팀 기본 파이프라인 기준선(AI100 129클립). 모델 호출 0.

흐름(S15P31E109-402 loop.py의 기본 단계): Gemma 임베딩(1초 1개) → KTS(분당 BASE_D개, 최소 구간 2초) → 구간 → [Luna 라벨 → 맥락 분석].
이번에는 [ ] 안의 Luna 단계를 돌리지 않고, 402 영수증으로 호출 수와 토큰만 추정한다.

  python run.py kts --run <id>        129클립 KTS(분당 1·2·4·6·8·12개) 계산과 시간 → runs/<id>/kts/<클립>.json, kts_timing.csv
  python run.py segments --run <id>   분당 BASE_D개 구간, 라벨에 보낼 프레임·호출 수 → runs/<id>/segments.json
  python run.py score --run <id>      f5 기준 경계로 채점(±2초 일대일) → runs/<id>/score.json, score.csv
  python run.py check --run <id>      재현 확인: 376 Gemma·KTS 사후 참고(시험 20클립)와 무작위 F1을 같은 코드로 다시 계산
  python run.py tokens --run <id>     402 영수증으로 Luna 라벨·맥락 분석 호출·토큰·대기 시간 추정 → runs/<id>/tokens.json
  python run.py embed-log --run <id>  400 처리 기록으로 임베딩 시간 집계 → runs/<id>/embed_timing.json

입력 경로: EGEMMA_DIR(400 emb 폴더), AI100 manifest는 저장소 data/ai_training_100_20261021.
고정 참조(refs/)는 다른 브랜치에서 복사한 원본이며 출처 커밋은 refs/SOURCES.json에 적는다.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import platform
import random
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
REFS = HERE / "refs"
EMB = pathlib.Path(os.environ.get("EGEMMA_DIR", REPO.parent / "S15P31E109-wt400/experiments/boundary_detection/20261103_S15P31E109-400_ai100_egemma/emb"))
MANIFEST = REPO / "data/ai_training_100_20261021/manifest.json"
sys.path.insert(0, str(REPO / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402  f5 bench.py와 같은 매처

DENS = (1, 2, 4, 6, 8, 12)          # f5 굵기(분당 경계 수)
SPARSE, DENSE = (1, 2), (6, 8, 12)  # f5 듬성·자세히 층
TOL = 2.0
SEED = 20261102                     # f5 무작위 대조 seed
N_RANDOM, N_BOOT = 200, 2000
CFG = dict(base_d=2, min_len=2, frames_per_seg=3, seg_batch=40, context_s=3)  # 402 CFG 기본 단계 값 + 403 분석 범위(앞뒤 3초)
SEG_DENS = (2, 4, 8)  # 구간·토큰을 낼 기본 분할 굵기: 402 기본(2)과 사용자 요청 비교(4·8, 2026-11-04)


def runs(a):
    d = HERE / "runs" / a
    d.mkdir(parents=True, exist_ok=True)
    return d


def clips():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))["clips"]
    return {"ai100-" + c["clip_sha256"][:12]: c for c in m}


def k_of(d, n):
    return max(1, round(d * n / 60))


# ---------- KTS: 402 loop.py kts() 그대로(커밋 a229dbb606, 코사인 Gram 동적 계획) ----------

def kts(feats: np.ndarray, k: int, min_len: int) -> list[int]:
    """feats를 k개 경계(k+1 구간)로 나눈 경계 프레임 번호(새 구간의 첫 프레임)."""
    n = len(feats)
    k = min(k, n // min_len - 1)
    if k <= 0:
        return []
    gram = feats @ feats.T
    prefix = np.zeros((n + 1, n + 1))
    prefix[1:, 1:] = gram.cumsum(0).cumsum(1)
    coh = np.full((n + 1, n + 1), -np.inf)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        coh[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int64)
    dp[0, 0] = 0.0
    for s in range(1, k + 2):
        for j in range(s * min_len, n + 1):
            ii = np.arange((s - 1) * min_len, j - min_len + 1)
            vals = dp[s - 1, ii] + coh[ii, j]
            b = int(np.argmax(vals))
            dp[s, j], back[s, j] = vals[b], ii[b]
    j, out = n, []
    for s in range(k + 1, 0, -1):
        j = int(back[s, j])
        if j > 0:
            out.append(j)
    return sorted(out)


def cmd_kts(a):
    out = runs(a.run)
    (out / "kts").mkdir(exist_ok=True)
    C = clips()
    rows = []
    t_all = time.perf_counter()
    for i, v in enumerate(sorted(C)):
        f = EMB / f"{v}.npy"
        raw = f.read_bytes()
        t0 = time.perf_counter()
        feats = np.load(f).astype(np.float64)
        load_s = time.perf_counter() - t0
        rec = dict(clip=v, n=len(feats), emb_sha256=hashlib.sha256(raw).hexdigest(), load_s=round(load_s, 4), by_d={}, seconds={})
        for d in DENS:
            t0 = time.perf_counter()
            cuts = kts(feats, k_of(d, len(feats)), CFG["min_len"])
            rec["seconds"][str(d)] = round(time.perf_counter() - t0, 4)
            rec["by_d"][str(d)] = cuts
        (out / "kts" / f"{v}.json").write_text(json.dumps(rec), encoding="utf-8")
        rows.append(rec)
        print(f"{i + 1}/{len(C)} {v} n={rec['n']} d2 {rec['seconds']['2']}s d12 {rec['seconds']['12']}s", flush=True)
    with (out / "kts_timing.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["clip", "n", "load_s"] + [f"kts_d{d}_s" for d in DENS])
        for r in rows:
            w.writerow([r["clip"], r["n"], r["load_s"]] + [r["seconds"][str(d)] for d in DENS])
    n = sum(r["n"] for r in rows)
    summ = dict(clips=len(rows), video_s=n, wall_s=round(time.perf_counter() - t_all, 1), cfg=CFG, emb_dir=str(EMB),
                cpu=platform.processor(), python=platform.python_version(), numpy=np.__version__,
                per_video_minute_s={str(d): round(60 * sum(r["seconds"][str(d)] for r in rows) / n, 4) for d in DENS},
                load_per_video_minute_s=round(60 * sum(r["load_s"] for r in rows) / n, 4))
    (out / "kts_run.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))


# ---------- 구간: 402 pick_frames 규칙과 403 분석 범위 ----------

def pick_frames(s: int, e: int) -> list[int]:
    m = CFG["frames_per_seg"]
    if e - s <= m:
        return list(range(s, e))
    return sorted({int(round(x)) for x in np.linspace(s + 0.5, e - 1.5, m)})


def segments_of(cuts, n, d):
    edges = [0] + list(cuts) + [n]
    segs = []
    for s, e in zip(edges[:-1], edges[1:]):
        segs.append(dict(s=s, e=e, frames=pick_frames(s, e), window=[max(0, s - CFG["context_s"]), min(n, e + CFG["context_s"])]))
    calls = [segs[i:i + CFG["seg_batch"]] for i in range(0, len(segs), CFG["seg_batch"])]
    return segs, [dict(segments=len(c), images=sum(len(x["frames"]) for x in c)) for c in calls]


def cmd_segments(a):
    out = runs(a.run)
    t0 = time.perf_counter()
    res = {}
    for f in sorted((out / "kts").glob("ai100-*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        res[r["clip"]] = {}
        for d in SEG_DENS:
            segs, calls = segments_of(r["by_d"][str(d)], r["n"], d)
            res[r["clip"]][str(d)] = dict(n=r["n"], segments=len(segs), label_calls=calls,
                                          window_s=sum(x["window"][1] - x["window"][0] for x in segs),
                                          seg_len=[x["e"] - x["s"] for x in segs])
    el = time.perf_counter() - t0
    tot = {}
    for d in map(str, SEG_DENS):
        rs = [v[d] for v in res.values()]
        n = sum(x["n"] for x in rs)
        L = [l for x in rs for l in x["seg_len"]]
        tot[d] = dict(clips=len(rs), video_s=n, segments=sum(x["segments"] for x in rs),
                      label_calls=sum(len(x["label_calls"]) for x in rs), images=sum(c["images"] for x in rs for c in x["label_calls"]),
                      window_s=sum(x["window_s"] for x in rs), seg_len_mean=round(float(np.mean(L)), 2), seg_len_median=float(np.median(L)),
                      seg_len_min=int(min(L)), seg_len_max=int(max(L)))
    (out / "segments.json").write_text(json.dumps(dict(cfg=CFG, seconds=round(el, 4), total=tot, clips=res), ensure_ascii=False), encoding="utf-8")
    print(json.dumps(dict(seconds=round(el, 4), total=tot), ensure_ascii=False, indent=1))


# ---------- 채점: f5 bench.py와 같은 규칙 ----------

def load_refs():
    ref = json.loads((REFS / "f5_reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    split = json.loads((REFS / "f5_split.json").read_text(encoding="utf-8"))
    return ref, split


def fit_feats(e, n):  # f5 bench.fit_feats: 기준 초 수 n에 맞춰 자르거나 마지막 행을 늘린다
    e = np.asarray(e, np.float64)
    return e[:n] if len(e) >= n else np.vstack([e, np.repeat(e[-1:], n - len(e), 0)])


def counts(pred, ref):
    return {d: (len(match_boundaries(pred[d], ref[d], TOL)), len(pred[d]), len(ref[d])) for d in DENS}


def random_counts(v, n, ref):
    out = {}
    for d in DENS:
        rng = random.Random(f"{SEED}|{v}|{d}")
        k = k_of(d, n)
        tps = [len(match_boundaries(sorted(rng.uniform(1.0, n - 1.0) for _ in range(k)), ref[d], TOL)) if n > 2 else 0
               for _ in range(N_RANDOM)]
        out[d] = (float(np.mean(tps)), k, len(ref[d]))
    return out


def prf(c, vids):
    res = {}
    for d in DENS:
        tp = sum(c[v][d][0] for v in vids); p = sum(c[v][d][1] for v in vids); r = sum(c[v][d][2] for v in vids)
        res[d] = dict(P=tp / p if p else 0.0, R=tp / r if r else 0.0, F1=2 * tp / (p + r) if p + r else 0.0, tp=tp, pred=p, ref=r)
    return res


def regimes(F):
    return {tag: float(np.mean([F[d] for d in ds])) for tag, ds in (("sparse", SPARSE), ("d4", (4,)), ("dense", DENSE), ("all", DENS))}


def pipeline_preds(v, run):
    """파이프라인 그대로: 임베딩 길이로 KTS, 경계 프레임 j → j - 0.5초(f5·402 관례). 기준 길이를 넘는 경계는 그대로 둔다."""
    r = json.loads((HERE / "runs" / run / "kts" / f"{v}.json").read_text(encoding="utf-8"))
    return {d: [j - 0.5 for j in r["by_d"][str(d)]] for d in DENS}, r["n"]


def table(rows, vids, upper=None):
    F = {name: {d: x["F1"] for d, x in prf(c, vids).items()} for name, c in rows.items()}
    out = {}
    for name, c in rows.items():
        P = prf(c, vids)
        out[name] = dict(by_d={str(d): {k: (round(x, 4) if isinstance(x, float) else x) for k, x in P[d].items()} for d in DENS},
                         **{k: round(x, 4) for k, x in regimes(F[name]).items()})
    if "_random" in F and upper:
        lo = regimes(F["_random"])
        for name in rows:
            if name.startswith("_"):
                continue
            m = regimes(F[name])
            out[name].update({f"ratio_{t}": round((m[t] - lo[t]) / (upper[t] - lo[t]), 4) for t in m})
    return out


def boot(rows, vids, name, upper):
    rng = random.Random(SEED)
    keys = ("sparse", "d4", "dense", "all")
    acc = {k: [] for k in keys}
    for _ in range(N_BOOT):
        s = [rng.choice(vids) for _ in vids]
        F = {d: x["F1"] for d, x in prf(rows[name], s).items()}
        for k, val in regimes(F).items():
            acc[k].append(val)
    return {k: [round(float(x), 4) for x in np.percentile(acc[k], [2.5, 97.5])] for k in keys}


def cmd_score(a):
    out = runs(a.run)
    ref, split = load_refs()
    test, dev = split["test"], split["dev"]
    up_test = json.loads((REFS / "f5_test_random_upper.json").read_text(encoding="utf-8"))["_upper"]
    rows = {"pipeline_kts_m2": {}, "_random": {}}
    lengths = {}
    for v in sorted(ref):
        n = ref[v]["n"]
        r = {d: ref[v]["by_d"][str(d)] for d in DENS}
        p, n_emb = pipeline_preds(v, a.run)
        lengths[v] = dict(n_ref=n, n_emb=n_emb)
        rows["pipeline_kts_m2"][v] = counts(p, r)
        rows["_random"][v] = random_counts(v, n, r)
    res = dict(meta=dict(tol=TOL, seed=SEED, n_random=N_RANDOM, n_boot=N_BOOT, cfg=CFG,
                         length_mismatch=[v for v, x in lengths.items() if x["n_ref"] != x["n_emb"]]),
               test20=table(rows, test, up_test), dev101=table(rows, dev), all121=table(rows, test + dev),
               test20_ci=boot(rows, test, "pipeline_kts_m2", up_test), test20_upper=up_test)
    (out / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    with (out / "score.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["set", "method", "per_min", "tp", "pred", "ref", "P", "R", "F1"])
        for s in ("test20", "dev101", "all121"):
            for name, row in res[s].items():
                for d, x in row["by_d"].items():
                    w.writerow([s, name, d, x["tp"], x["pred"], x["ref"], x["P"], x["R"], x["F1"]])
    for s in ("test20", "dev101", "all121"):
        print(s, {k: v for k, v in res[s]["pipeline_kts_m2"].items() if k != "by_d"}, "random", {k: v for k, v in res[s]["_random"].items() if k != "by_d"})
    print("test20 CI", res["test20_ci"], "length mismatch", len(res["meta"]["length_mismatch"]))


def cmd_check(a):
    """376 test_gemma_posthoc(271 코사인 KTS, 최소 3초)과 같은 계산을 400 임베딩으로 다시 해서 표가 같은지 본다."""
    spec = importlib.util.spec_from_file_location("kts271", REPO / "experiments/boundary_detection/20261028_S15P31E109-271_kts_repetition/run.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    ref, split = load_refs()
    test = split["test"]
    saved = json.loads((REFS / "f5_test_gemma_posthoc.json").read_text(encoding="utf-8"))["table"]
    rows = {"gemma_kts_m3": {}, "_random": {}}
    for v in test:
        n = ref[v]["n"]
        r = {d: ref[v]["by_d"][str(d)] for d in DENS}
        feats = fit_feats(np.load(EMB / f"{v}.npy"), n)
        cuts_by, _ = mod.kts_all_counts(feats, max(k_of(d, n) for d in DENS), 3)
        pred = {d: [j - 0.5 for j in cuts_by[min(k_of(d, n), max(cuts_by))]] for d in DENS}
        rows["gemma_kts_m3"][v] = counts(pred, r)
        rows["_random"][v] = random_counts(v, n, r)
    mine = {name: {d: round(x["F1"], 4) for d, x in prf(c, test).items()} for name, c in rows.items()}
    want = {"gemma_kts_m3": {d: saved["gemma_kts_m3"][f"d{d}"]["v"] for d in DENS},
            "_random": {d: saved["_random"][f"d{d}"]["v"] for d in DENS}}
    diff = {name: {d: round(mine[name][d] - want[name][d], 4) for d in DENS} for name in mine}
    res = dict(recomputed=mine, saved=want, diff=diff, same=all(abs(x) < 5e-5 for dd in diff.values() for x in dd.values()))
    (runs(a.run) / "check_376_posthoc.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


# ---------- Luna 단계 추정: 402 dev10_v1 기본 단계 영수증 ----------

def linfit(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    b, a = np.polyfit(x, y, 1)
    pred = a + b * x
    return dict(a=round(float(a), 2), b=round(float(b), 4), max_abs_err=round(float(np.max(np.abs(pred - y))), 1),
                r2=round(float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()), 4), n=len(x))


def cmd_tokens(a):
    out = runs(a.run)
    rec = json.loads((REFS / "r402_dev10_v1_base_calls.json").read_text(encoding="utf-8"))
    lab = [r for r in rec if r["kind"] == "label_base"]
    ctx = [r for r in rec if r["kind"] == "context_r0"]
    for r in ctx:
        r["segments"] = r["base_bounds"] + 1
    fits = dict(
        label_input=linfit([r["images"] for r in lab], [r["input_tokens"] for r in lab]),
        label_output=linfit([r["images"] for r in lab], [r["output_tokens"] for r in lab]),
        label_wait=linfit([r["images"] for r in lab], [r["elapsed"] for r in lab]),
        context_input=linfit([r["segments"] for r in ctx], [r["input_tokens"] for r in ctx]),
        context_output=linfit([r["segments"] for r in ctx], [r["output_tokens"] for r in ctx]),
        context_wait=linfit([r["segments"] for r in ctx], [r["elapsed"] for r in ctx]))
    observed = dict(label_calls=len(lab), context_calls=len(ctx),
                    cached_share=round(sum(r["cached_input_tokens"] for r in rec) / sum(r["input_tokens"] for r in rec), 4),
                    reasoning_share_of_output=round(sum(r["reasoning_output_tokens"] for r in rec) / sum(r["output_tokens"] for r in rec), 4))
    seg = json.loads((out / "segments.json").read_text(encoding="utf-8"))
    f = lambda k, x: fits[k]["a"] + fits[k]["b"] * x
    est = {}
    for d in map(str, SEG_DENS):
        t = dict(label_calls=0, context_calls=0, input=0.0, output=0.0, wait_s=0.0)
        video = 0
        for v, x in seg["clips"].items():
            x = x[d]; video += x["n"]
            for c in x["label_calls"]:
                t["label_calls"] += 1
                t["input"] += f("label_input", c["images"]); t["output"] += f("label_output", c["images"]); t["wait_s"] += f("label_wait", c["images"])
            t["context_calls"] += 1
            t["input"] += f("context_input", x["segments"]); t["output"] += f("context_output", x["segments"]); t["wait_s"] += f("context_wait", x["segments"])
        m = video / 60
        est[d] = dict(video_min=round(m, 2), label_calls=t["label_calls"], context_calls=t["context_calls"],
                      input_tokens=round(t["input"]), output_tokens=round(t["output"]), wait_s_sequential=round(t["wait_s"], 1),
                      per_video_minute=dict(input=round(t["input"] / m, 1), output=round(t["output"] / m, 1), wait_s=round(t["wait_s"] / m, 2)))
    res = dict(source="refs/r402_dev10_v1_base_calls.json (402 커밋 a229dbb606 runs/dev10_v1 label_base·context_r0)",
               assumptions=["402 기본 단계와 같은 지시문·448px·구간당 3장·한 번에 40구간", "형식 재요청 없음(402 기본 단계 23번 모두 1번에 성공)",
                            "토큰·대기 시간은 이미지 수(라벨)·구간 수(맥락)에 선형", "피드백 루프(재분할·재라벨) 호출은 넣지 않음"],
               fits=fits, observed=observed, estimate=est)
    (out / "tokens.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(fits=fits, observed=observed, estimate=est), ensure_ascii=False, indent=1))


# ---------- 임베딩 시간: 400 처리 기록 ----------

def cmd_embed_log(a):
    logs = sorted((EMB / "_log").glob("*.jsonl"))
    per = {}
    for p in logs:
        R = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        dur = sum(r["duration_s"] for r in R); sec = sum(r["seconds"] for r in R)
        per[p.stem] = dict(clips=len(R), video_s=round(dur, 1), seconds=round(sec, 1), s_per_video_min=round(60 * sec / dur, 2),
                           devices=sorted({r.get("device", "") for r in R}))
    dur = sum(x["video_s"] for x in per.values()); sec = sum(x["seconds"] for x in per.values())
    res = dict(source="400 emb/_log/*.jsonl (각자 PC에서 embed.py, FP32, 640px JPEG, 280토큰)", people=per,
               total=dict(clips=sum(x["clips"] for x in per.values()), video_s=round(dur, 1), seconds=round(sec, 1),
                          s_per_video_min=round(60 * sec / dur, 2)))
    (runs(a.run) / "embed_timing.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["kts", "segments", "score", "check", "tokens", "embed-log"])
    ap.add_argument("--run", default="baseline_v1")
    A = ap.parse_args()
    {"kts": cmd_kts, "segments": cmd_segments, "score": cmd_score, "check": cmd_check, "tokens": cmd_tokens,
     "embed-log": cmd_embed_log}[A.cmd](A)
