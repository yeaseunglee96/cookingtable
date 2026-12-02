"""인코더 × 분할기 후보 생성과 채점(config.yaml 사전 고정).

  python run_enc.py candidates --run enc_v1   # 라벨 미사용 → runs/<run>/candidates/<key>.json, run.json
  python run_enc.py evaluate   --run enc_v1   # metrics.csv, deltas.csv, events.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FAM = HERE.parent / "20261028_S15P31E109-301_s1_method_families"
sys.path.insert(0, str(FAM))
from common import ROOT, S1B, S1B_CANDIDATES, benchmarks, budget_counts, kts_boundaries, ranked_peaks, videos  # noqa: E402
import run as fam  # noqa: E402  (families 채점 함수 재사용: counts_for, prf, boot_delta, hits, event_type, write)

SEED = 20261028
GEMMA = S1B / "runs/20261019_unified/features"
IVN_RUNS = ROOT / "experiments/boundary_detection/20261021_nokey_internvideo_next_features/runs"
IVN = [IVN_RUNS / "20261021_ivn_large_v1/features", IVN_RUNS / "20261021_ivn_sheets13_v1/features"]  # 두 폴더에 겹치는 영상은 값이 같음(최대 차 0)
CACHE = HERE / "cache"
ENCODERS = ["gemma", "ivn", "siglip2", "pecore", "vjepa2"]
DECODERS = ["kts", "wc2", "wc3"]  # ASOT 는 외부 코드 실행 권한 보류로 미실행(config.yaml not_run)


def load(enc, key):
    if enc == "gemma":
        p = GEMMA / f"sha256-{key}.egemma2_280tok_full_1fps_fp32.npz"
        return np.load(p)["frames"].astype(np.float64) if p.exists() else None
    if enc == "ivn":
        for d in IVN:
            p = d / f"sha256-{key}.ivn_large_224_centred4s_1fps.npz"
            if p.exists():
                return np.load(p)["clip"].astype(np.float64)
        return None
    p = CACHE / key / f"{enc}.npz"
    return np.load(p)["x"].astype(np.float64) if p.exists() else None


def norm(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def window_change(x, w):
    s = np.zeros(len(x))
    for i in range(1, len(x)):
        a, b = x[max(0, i - w):i].mean(0), x[i:i + w].mean(0)
        s[i] = 1 - a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-10)
    return s


def ranked(score):
    t = np.arange(len(score), dtype=float)
    return [float(t[i]) for i in ranked_peaks(t, score, gap=3.0)]


def decode(x, dec, counts):
    if dec == "kts":
        return {key: kts_boundaries(x, k, 3) for key, k in counts.items()}
    if dec in ("wc2", "wc3"):
        r = ranked(window_change(x, int(dec[-1])))
        return {key: sorted(round(t, 3) for t in r[:k]) for key, k in counts.items()}
    raise ValueError(dec)


def cmd_candidates(run):
    out = HERE / "runs" / run
    (out / "candidates").mkdir(parents=True, exist_ok=True)
    timing = defaultdict(float)
    for key, v in sorted(videos().items()):
        counts = budget_counts(v["duration_s"])
        res = {}
        for enc in ENCODERS:
            x = load(enc, key)
            if x is None:
                continue
            x = norm(x)
            for dec in DECODERS:
                t0 = time.perf_counter()
                res[f"{enc}__{dec}"] = decode(x, dec, counts)
                timing[f"{enc}__{dec}"] += time.perf_counter() - t0
        (out / "candidates" / f"{key}.json").write_text(json.dumps({"key": key, "duration_s": v["duration_s"], "methods": res}), encoding="utf-8")
        print(key, len(res), flush=True)
    (out / "run.json").write_text(json.dumps({
        "run": run, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "config_sha256": hashlib.sha256((HERE / "config.yaml").read_bytes()).hexdigest(),
        "code_sha256": {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("run_enc.py", "extract_encoders.py")},
        "decode_seconds_total": {k: round(t, 2) for k, t in timing.items()},
        "labels_read": False, "model_api_calls": 0}, ensure_ascii=False, indent=1), encoding="utf-8")


def load_all(run):
    cand = defaultdict(dict)
    for p in (HERE / "runs" / run / "candidates").glob("*.json"):
        j = json.loads(p.read_text(encoding="utf-8"))
        for m, r in j["methods"].items():
            cand[m][j["key"]] = r
    for p in S1B_CANDIDATES.glob("*.json"):
        j = json.loads(p.read_text(encoding="utf-8"))
        key = j["oid"].split(":")[1][:12]
        for m in ("egemma_kts_1fps", "uniform", "egemma_window_change_1fps"):
            cand["ref_" + m][key] = j["methods"][m]
    return cand


def cmd_evaluate(run):
    out = HERE / "runs" / run
    cand = load_all(run)
    bench = benchmarks()
    rng = np.random.default_rng(SEED)
    metrics, deltas, events, cache = [], [], [], {}
    for b, items in bench.items():
        for m, c in cand.items():
            for budget in ("2", "4", "8"):
                for tol in (0.5, 1, 2, 3, 5):
                    rows = fam.counts_for(items, c, budget, tol)
                    if not rows:
                        continue
                    cache[(b, m, budget, tol)] = rows
                    tp, npred, ngt = np.sum(list(rows.values()), 0)
                    p, r, f = fam.prf(tp, npred, ngt)
                    metrics.append(dict(bench=b, method=m, budget=budget, tol=tol, videos=len(rows), tp=int(tp), pred=int(npred),
                                        gt=int(ngt), P=round(p, 4), R=round(r, 4), F1=round(f, 4)))
        for metric, budget, tol in (("F1", "4", 3), ("F1", "4", 1), ("F1", "4", 5), ("recall", "8", 3), ("F1", "2", 3)):
            base = cache.get((b, "ref_egemma_kts_1fps", budget, tol))
            for m in cand:
                if m == "ref_egemma_kts_1fps" or (b, m, budget, tol) not in cache:
                    continue
                pt, lo, hi, n = fam.boot_delta(items, cache[(b, m, budget, tol)], base, metric, rng, 2000)
                deltas.append(dict(bench=b, metric=metric, budget=budget, tol=tol, method=m, videos=n, delta=round(pt, 4),
                                   ci_lo=round(lo, 4), ci_hi=round(hi, 4),
                                   verdict="앞섬" if lo > 0 else ("뒤짐" if hi < 0 else "차이 확인 안 됨")))
        common = set.intersection(*[set(c) for c in cand.values()])
        its = [it for it in items if it["key"] in common]
        for m, c in cand.items():
            tally = defaultdict(lambda: [0, 0])
            for it in its:
                starts = {round(s, 3): lab for s, _, lab in it["intervals"][1:]}
                hit = fam.hits(it["boundaries"], c[it["key"]]["4"], 3)
                for g in it["boundaries"]:
                    et = fam.event_type(starts.get(g, ""))
                    tally[et][0] += g in hit
                    tally[et][1] += 1
            for et, (h, n) in tally.items():
                events.append(dict(bench=b, method=m, event=et, caught=h, total=n, rate=round(h / n, 4)))
    fam.write(out / "metrics.csv", metrics)
    fam.write(out / "deltas.csv", deltas)
    fam.write(out / "events.csv", events)
    print("done", len(metrics))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["candidates", "evaluate"])
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    {"candidates": cmd_candidates, "evaluate": cmd_evaluate}[a.cmd](a.run)
