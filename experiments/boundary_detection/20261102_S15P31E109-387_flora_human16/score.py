"""S15P31E109-387: FLORA 구간 출력을 A 16편 사람 정답으로 채점하고 기존 S1 후보와 비교한다.

    python score.py --results runs/human16_native --run human16_native

라벨은 이 파일에서만 읽는다(-301 common.benchmarks). 채점 함수는 -301 run.py(counts_for · prf · boot_delta)를,
비교 후보는 s1bench 저장 후보와 -302 enc_v2 · combo_v2 후보를 그대로 쓴다.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BD = HERE.parent
FAM = BD / "20261028_S15P31E109-301_s1_method_families"
ENC = BD / "20261028_S15P31E109-302_s1_paper_encoders"
sys.path.insert(0, str(FAM))
from common import ROOT, S1B_CANDIDATES, _read_csv, _starts, load_intervals  # noqa: E402
import run as fam  # noqa: E402


def a_items():
    """common.benchmarks()의 A 부분과 같은 계산. B 시트 영상(LFS) 존재 확인을 건너뛰려고 A만 따로 읽는다."""
    out = []
    for r in _read_csv(ROOT / "Dataset/manifest.csv"):
        key = r["oid"].split(":")[1][:12]
        iv = load_intervals(ROOT / r["annotation_path"])
        out.append(dict(key=key, cluster=r["source_group"], intervals=iv,
                        boundaries=_starts(iv, float(r["duration_s"]) + 1)))
    return out

SEED = 20261102
TOLS = (1, 2, 3, 5)
BUDGETS = ("2", "4", "8")
KEY_METHODS = ["ref_egemma_kts_1fps", "ref_uniform", "gemma__kts", "ivn__kts", "ivn__wc2", "gemma+ivn+pecore__wc3"]


def flora_boundaries(segments, duration, starts_only=False):
    vals = [s["start_s"] for s in segments] if starts_only else [v for s in segments for v in (s["start_s"], s["end_s"])]
    inside = sorted(v for v in vals if 1e-5 < v < duration - 1e-5)
    return fam.merge_gap(inside, 1.0)


def load_flora(results: Path):
    out, info = {}, {}
    for p in sorted((results / "clips").glob("*/result.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        sha = r["input_sha256"]
        if p.parent.name != sha:
            raise ValueError(f"folder/sha mismatch {p}")
        key, dur = sha[:12], float(r["source_duration_s"])
        out[key] = {"native": flora_boundaries(r["segments"], dur), "starts": flora_boundaries(r["segments"], dur, True)}
        info[key] = dict(duration_s=dur, segments=len(r["segments"]), windows=r.get("windows"),
                         inference_s=r.get("inference_seconds"), total_s=r.get("total_seconds"),
                         peak_alloc_gb=round(r.get("peak_allocated_bytes", 0) / 1e9, 3), sampling=r.get("sampling"))
    failures = [json.loads(p.read_text(encoding="utf-8")) for p in (results / "clips").glob("*/failure.json")]
    return out, info, failures


def load_others():
    cand = defaultdict(dict)
    for run in ("enc_v2", "combo_v2"):
        for p in (ENC / "runs" / run / "candidates").glob("*.json"):
            j = json.loads(p.read_text(encoding="utf-8"))
            for m, r in j["methods"].items():
                cand[m][j["key"]] = r
    for p in S1B_CANDIDATES.glob("*.json"):
        j = json.loads(p.read_text(encoding="utf-8"))
        key = j["oid"].split(":")[1][:12]
        for m in ("egemma_kts_1fps", "uniform"):
            cand["ref_" + m][key] = j["methods"][m]
    return cand


def pooled(rows):
    tp, npred, ngt = np.sum(list(rows.values()), 0)
    return int(tp), int(npred), int(ngt), fam.prf(tp, npred, ngt)


def random_same_count(items, flora, tol, rng, reps=200):
    f1s = []
    for _ in range(reps):
        tot = np.zeros(3)
        for it in items:
            n = len(flora[it["key"]]["native"])
            dur = it["duration_s"]
            pred = sorted(rng.uniform(0, dur, n).round(3).tolist()) if n else []
            tot += (fam.match(it["boundaries"], pred, tol)["found"] if pred else 0, n, len(it["boundaries"]))
        f1s.append(fam.prf(*tot)[2])
    return float(np.mean(f1s)), float(np.percentile(f1s, 2.5)), float(np.percentile(f1s, 97.5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    out = HERE / "runs" / a.run
    out.mkdir(parents=True, exist_ok=True)
    flora, info, failures = load_flora(a.results)
    items = [dict(it, duration_s=info[it["key"]]["duration_s"]) for it in a_items() if it["key"] in flora]
    if not items:
        raise SystemExit("no FLORA results matched A")
    keys = {it["key"] for it in items}
    others = load_others()
    rng = np.random.default_rng(SEED)

    metrics, cache = [], {}
    def add(method, cand, budget, tol):
        rows = fam.counts_for(items, cand, budget, tol)
        if {k for k in rows} != keys:
            return
        tp, npred, ngt, (p, r, f) = pooled(rows)
        cache[(method, budget, tol)] = rows
        metrics.append(dict(method=method, budget=budget, tol=tol, videos=len(rows), tp=tp, pred=npred, gt=ngt,
                            per_min=round(npred / sum(it["duration_s"] for it in items) * 60, 2),
                            P=round(p, 4), R=round(r, 4), F1=round(f, 4), F1_lo="", F1_hi=""))
    for tol in TOLS:
        add("flora", flora, "native", tol)
        add("flora_starts", flora, "starts", tol)
        for m, c in others.items():
            for b in BUDGETS:
                add(m, c, b, tol)
    minutes = sum(it["duration_s"] for it in items) / 60
    flora_rate = sum(len(flora[k]["native"]) for k in keys) / minutes
    nearest = min(BUDGETS, key=lambda b: abs(int(b) - flora_rate))

    for tol in TOLS:
        mean, lo, hi = random_same_count(items, flora, tol, rng)
        metrics.append(dict(method="random_same_count", budget="native", tol=tol, videos=len(items), tp="", pred="", gt="",
                            per_min=round(flora_rate, 2), P="", R="", F1=round(mean, 4), F1_lo=round(lo, 4), F1_hi=round(hi, 4)))

    deltas = []
    for tol in (1, 3, 5):
        for ref in KEY_METHODS:
            for b in sorted({nearest, "4"}):
                if (ref, b, tol) not in cache:
                    continue
                pt, lo, hi, n = fam.boot_delta(items, cache[("flora", "native", tol)], cache[(ref, b, tol)], "F1", rng, 2000)
                deltas.append(dict(metric="F1", tol=tol, flora="native", ref=ref, ref_budget=b, videos=n, delta=round(pt, 4),
                                   ci_lo=round(lo, 4), ci_hi=round(hi, 4),
                                   verdict="앞섬" if lo > 0 else ("뒤짐" if hi < 0 else "차이 확인 안 됨")))

    per_video = []
    for it in items:
        k, d = it["key"], it["duration_s"]
        fb = flora[k]["native"]
        found = fam.match(it["boundaries"], fb, 3)["found"] if fb else 0
        p, r, f = fam.prf(found, len(fb), len(it["boundaries"]))
        per_video.append(dict(key=k, cluster=it["cluster"], duration_s=d, gt=len(it["boundaries"]), flora=len(fb),
                              gt_per_min=round(len(it["boundaries"]) / d * 60, 2), flora_per_min=round(len(fb) / d * 60, 2),
                              over_ratio=round(len(fb) / max(1, len(it["boundaries"])), 2),
                              P3=round(p, 4), R3=round(r, 4), F1_3=round(f, 4),
                              **{kk: v for kk, v in info[k].items() if kk != "duration_s"}))
    fam.write(out / "metrics.csv", metrics)
    fam.write(out / "deltas.csv", deltas)
    fam.write(out / "per_video.csv", [{kk: (json.dumps(v) if isinstance(v, dict) else v) for kk, v in r.items()} for r in per_video])
    primary = next(m for m in metrics if m["method"] == "flora" and m["tol"] == 3)
    summary = dict(task="S15P31E109-387", run=a.run, videos_scored=len(items), videos_expected=16, failures=len(failures),
                   minutes=round(minutes, 2), flora_per_min=round(flora_rate, 2),
                   gt_per_min=round(sum(len(it["boundaries"]) for it in items) / minutes, 2), nearest_budget=nearest,
                   primary=primary, deltas_tol3=[d for d in deltas if d["tol"] == 3],
                   reference="human_reviewed_personal (A Dataset)", labels_read_in="score.py only")
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(dict(videos=len(items), flora_per_min=summary["flora_per_min"], gt_per_min=summary["gt_per_min"],
                          F1_3=primary["F1"], nearest_budget=nearest), ensure_ascii=False))


if __name__ == "__main__":
    main()
