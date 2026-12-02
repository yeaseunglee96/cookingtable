"""S1 새 방법 계열 비교 실행.

  python run.py candidates --run <id>   # 라벨 없이 후보 고정 → runs/<id>/candidates/<key>.json, run.json(설정 해시)
  python run.py evaluate   --run <id>   # 채점(A Dataset 16편, B 시트 15편) → metrics.csv, deltas.csv, events.csv, complement.csv

모델 API 호출 없음.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import CACHE, ROOT, S1B_CANDIDATES, benchmarks, budget_counts, match, videos  # noqa: E402

CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
REFS = CFG["references_from_s1bench"]
TOLS = CFG["tolerances_s"]


def git(*a):
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), *a], text=True).strip()
    except Exception:
        return None


def uniform(d, counts):
    return {key: [round(float(x), 3) for x in np.linspace(0, d, k + 2)[1:-1]] for key, k in counts.items()}


def cmd_candidates(run):
    from methods import METHODS, Feats
    out = HERE / "runs" / run
    (out / "candidates").mkdir(parents=True, exist_ok=True)
    timing = defaultdict(float)
    vids = videos()
    for key, v in sorted(vids.items()):
        if not (CACHE / key / "gpu.npz").exists() or not (CACHE / key / "low_4hz.npz").exists():
            print("missing features", key)
            continue
        F = Feats(key)
        counts = budget_counts(v["duration_s"])
        res = {"uniform_new": uniform(v["duration_s"], counts)}
        for name, fn in METHODS.items():
            t0 = time.perf_counter()
            res[name] = fn(F, counts)
            timing[name] += time.perf_counter() - t0
        (out / "candidates" / f"{key}.json").write_text(json.dumps({"key": key, "video": str(v["path"].relative_to(ROOT)),
                                                                     "duration_s": v["duration_s"], "methods": res},
                                                                    ensure_ascii=False, indent=1), encoding="utf-8")
        print(key, "ok", flush=True)
    feat_secs = {}
    for key in vids:
        for stage in ("low_4hz",):
            p = CACHE / key / f"{stage}.json"
            if p.exists():
                feat_secs[key] = json.loads(p.read_text())["seconds"]
    (out / "run.json").write_text(json.dumps({
        "run": run, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "config_sha256": hashlib.sha256((HERE / "config.yaml").read_bytes()).hexdigest(),
        "code_sha256": {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("common.py", "extract.py", "methods.py", "run.py")},
        "git_head": git("rev-parse", "HEAD"), "git_dirty_paths": git("status", "--porcelain", "--", str(HERE)),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "candidate_seconds_total": {k: round(t, 2) for k, t in timing.items()},
        "low_feature_seconds_per_video": feat_secs,
        "labels_read": False, "model_api_calls": 0}, ensure_ascii=False, indent=1), encoding="utf-8")


def load_candidates(run):
    cand = defaultdict(dict)  # method -> key -> budget -> list
    for p in (HERE / "runs" / run / "candidates").glob("*.json"):
        j = json.loads(p.read_text(encoding="utf-8"))
        for m, r in j["methods"].items():
            cand[m][j["key"]] = r
    for p in S1B_CANDIDATES.glob("*.json"):
        j = json.loads(p.read_text(encoding="utf-8"))
        key = j["oid"].split(":")[1][:12]
        for m in REFS:
            if m in j["methods"]:
                cand["ref_" + m][key] = j["methods"][m]
    return cand


def event_type(label):
    for name, words in CFG["event_types"].items():
        if any(w in label.lower() for w in words):
            return name
    return "other"


def counts_for(items, cand, budget, tol):
    rows = {}
    for it in items:
        if it["key"] not in cand or budget not in cand[it["key"]]:
            continue
        pred = cand[it["key"]][budget]
        found = match(it["boundaries"], pred, tol)["found"] if pred else 0
        rows[it["key"]] = (found, len(pred), len(it["boundaries"]))
    return rows


def prf(tp, npred, ngt):
    p = tp / npred if npred else 0.0
    r = tp / ngt if ngt else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def boot_delta(items, ra, rb, metric, rng, B):
    keys = [it["key"] for it in items if it["key"] in ra and it["key"] in rb]
    clusters = defaultdict(list)
    for it in items:
        if it["key"] in keys:
            clusters[it["cluster"]].append(it["key"])
    cl = list(clusters)

    def stat(ks):
        a = np.sum([ra[k] for k in ks], 0)
        b = np.sum([rb[k] for k in ks], 0)
        ia = 1 if metric == "recall" else 2
        return prf(*a)[ia] - prf(*b)[ia]

    point = stat(keys)
    sims = []
    for _ in range(B):
        pick = rng.integers(0, len(cl), len(cl))
        ks = [k for i in pick for k in clusters[cl[i]]]
        sims.append(stat(ks))
    lo, hi = np.percentile(sims, [2.5, 97.5])
    return point, lo, hi, len(keys)


def cmd_evaluate(run):
    out = HERE / "runs" / run
    cand = load_candidates(run)
    bench = benchmarks()
    rng = np.random.default_rng(CFG["comparison"]["bootstrap"]["seed"])
    B = CFG["comparison"]["bootstrap"]["resamples"]
    metrics, per_video = [], []
    cache = {}
    for bname, items in bench.items():
        for m, c in cand.items():
            for budget in ("2", "4", "8"):
                for tol in TOLS:
                    rows = counts_for(items, c, budget, tol)
                    if not rows:
                        continue
                    cache[(bname, m, budget, tol)] = rows
                    tp, npred, ngt = np.sum(list(rows.values()), 0)
                    p, r, f = prf(tp, npred, ngt)
                    vf = [prf(*x)[2] for x in rows.values()]
                    metrics.append(dict(bench=bname, method=m, budget=budget, tol=tol, videos=len(rows), tp=int(tp),
                                        pred=int(npred), gt=int(ngt), P=round(p, 4), R=round(r, 4), F1=round(f, 4),
                                        macro_F1=round(float(np.mean(vf)), 4)))
                    if budget == "4" and tol == 3:
                        for k, x in rows.items():
                            per_video.append(dict(bench=bname, method=m, key=k, tp=x[0], pred=x[1], gt=x[2], F1=round(prf(*x)[2], 4)))
    write(out / "metrics.csv", metrics)
    write(out / "per_video_b4_t3.csv", per_video)

    settings = [("F1", "4", 3), ("F1", "4", 5), ("F1", "4", 1), ("recall", "8", 3), ("F1", "2", 3)]
    deltas = []
    for bname, items in bench.items():
        for metric, budget, tol in settings:
            for base in ("ref_egemma_kts_1fps", "uniform_new"):
                rb = cache.get((bname, base, budget, tol))
                if not rb:
                    continue
                for m in cand:
                    if m == base or (bname, m, budget, tol) not in cache:
                        continue
                    pt, lo, hi, n = boot_delta(items, cache[(bname, m, budget, tol)], rb, metric, rng, B)
                    verdict = "앞섬" if lo > 0 else ("뒤짐" if hi < 0 else "차이 확인 안 됨")
                    deltas.append(dict(bench=bname, metric=metric, budget=budget, tol=tol, method=m, baseline=base, videos=n,
                                       delta=round(pt, 4), ci_lo=round(lo, 4), ci_hi=round(hi, 4), verdict=verdict))
    write(out / "deltas.csv", deltas)

    # 사건 유형별 포착률(분당 4개, ±3초) — 경계 직후 구간 라벨의 키워드 분류
    events = []
    for bname, items in bench.items():
        # 모든 방법이 후보를 가진 영상만(B 는 기존 후보가 있는 13편) — 같은 경계 집합에서 비교한다
        common = set.intersection(*[set(c) for c in cand.values() if any("4" in v for v in c.values())])
        items = [it for it in items if it["key"] in common]
        inv = []
        for it in items:
            starts = {round(s, 3): lab for s, _, lab in it["intervals"][1:]}
            for b in it["boundaries"]:
                inv.append((it["key"], b, event_type(starts.get(b, ""))))
        tally = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        for m, c in cand.items():
            for it in items:
                if it["key"] not in c:
                    continue
                if "4" not in c[it["key"]]:
                    continue
                pred = c[it["key"]]["4"]
                hit = hits(it["boundaries"], pred, 3)
                for key, b, et in inv:
                    if key == it["key"]:
                        tally[m][et][0] += b in hit
                        tally[m][et][1] += 1
        for m, d in tally.items():
            for et, (h, n) in d.items():
                events.append(dict(bench=bname, method=m, event=et, caught=h, total=n, rate=round(h / n, 4) if n else None))
    write(out / "events.csv", events)

    # 상보성: Gemma · KTS(분당 2) + 방법 X(분당 2) 합집합의 ±3초 재현율과, Gemma 분당 4 와 비교
    comp = []
    for bname, items in bench.items():
        g = cand.get("ref_egemma_kts_1fps", {})
        for m, c in cand.items():
            tot = hit_union = hit_x_only = hit_g4 = n = used = 0
            for it in items:
                if it["key"] not in c or it["key"] not in g or "2" not in c[it["key"]]:
                    continue  # 두 방법 모두 후보가 있는 영상만(B 는 Gemma 후보가 있는 13편)
                used += 1
                gb = it["boundaries"]
                g2, x2 = g[it["key"]]["2"], c[it["key"]]["2"]
                union = merge_gap(g2 + x2)
                hu = hits(gb, union, 3)
                hg = hits(gb, g2, 3)
                hx = hits(gb, x2, 3)
                hit_union += len(hu)
                hit_x_only += len(hx - hg)
                hit_g4 += len(hits(gb, g[it["key"]]["4"], 3))
                tot += len(gb)
                n += len(union)
            if tot:
                comp.append(dict(bench=bname, method=m, videos=used, gt=tot, union_pred=n, union_recall=round(hit_union / tot, 4),
                                 gemma4_recall=round(hit_g4 / tot, 4), only_x_vs_gemma2=hit_x_only))
    write(out / "complement.csv", comp)
    print("done", len(metrics), "metric rows")


def hits(gt, pred, tol):
    if not pred:
        return set()
    return {m["label_boundary_s"] for m in match(gt, pred, tol)["matches"]}


def merge_gap(ts, gap=1.0):
    out = []
    for t in sorted(ts):
        if not out or t - out[-1] >= gap:
            out.append(t)
    return out


def write(path, rows):
    if not rows:
        return
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["candidates", "evaluate"])
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    {"candidates": cmd_candidates, "evaluate": cmd_evaluate}[a.cmd](a.run)
