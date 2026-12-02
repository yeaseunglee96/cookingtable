"""Luna 라벨 낱말 정리로 '같은 설정 두 번 읽기'의 경계 일치(천장)가 오르는지 잰다. 새 Luna 호출 0회.

정의는 preregistration.md. 채점은 f5 벤치마크(bench.py)를 읽기 전용으로 불러 같은 강도·봉우리·±2초 짝짓기를 쓴다.
  python run.py dev    dev_clips.json의 개발 클립에서 정리 규칙 후보를 모두 채점 → runs/dev/results.json
  python run.py test   choice.json이 커밋된 뒤에만, 시험 20클립에 N0와 고른 규칙 하나를 한 번 적용 → runs/test/results.json
"""
import argparse
import collections
import importlib.util
import json
import pathlib
import random
import subprocess
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WS = pathlib.Path("C:/Users/SSAFY/Desktop/robotable_hj_workspace")
F5 = WS / "S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark"
SEED, N_BOOT = 20261102, 2000
sys.path.insert(0, str(HERE))
import norm  # noqa: E402


def load_bench():
    spec = importlib.util.spec_from_file_location("bench_f5", F5 / "bench.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    b.setup(WS / "shared-data")
    return b


B = load_bench()
lab = B.lab
NORMED = {}
CLUSTERS = {}
_rows = lab.luna_rows
lab.luna_rows = lambda vid, kind="b18": NORMED[(vid, kind)] if (vid, kind) in NORMED else _rows(vid, kind)
import zeroshot as zs  # noqa: E402  (bench가 경로를 잡은 뒤)


def embed(strings):
    e = zs.text_embed(list(strings))
    return np.asarray(e, float)


# ---------- 규칙 ----------

def dev_vocab(clips):
    """개발 클립 두 판독(기준·다시 읽기)의 N1 어휘와 빈도. 규칙의 대표 낱말 후보는 여기서만 나온다."""
    raw = collections.Counter(); vraw = collections.Counter()
    for v in clips:
        for kind in ("b120f", "rr"):
            for r in _rows(v, kind):
                raw[norm._clean(r.get("object"))] += 1
                vraw[norm.verb1(r.get("verb"))] += 1
    vocab = set(raw)
    obj = collections.Counter()
    for w, c in raw.items():
        obj[norm.obj1(w, vocab)] += c
    return vocab, obj, vraw


def make_rules(vocab, ofreq, vfreq):
    rules = {"N0": lambda rows: rows, "N1": lambda rows: norm.n1(rows, vocab), "N2": lambda rows: norm.n2(rows, vocab),
             "N3": lambda rows: norm.n3(rows, vocab)}
    oreps = [w for w, _ in ofreq.most_common() if w and w not in norm.GENERIC]
    vreps = [w for w, _ in vfreq.most_common() if w and w != "none"]
    for tau in (0.80, 0.85, 0.90):
        ocl = norm.Clusterer(embed, oreps, tau, "a photo of {} in a kitchen")
        vcl = norm.Clusterer(embed, vreps, tau, "a person {} food in a kitchen")
        rules[f"N4_t{int(tau * 100)}"] = (lambda o, c: lambda rows: norm.n4(rows, vocab, o, c))(ocl, vcl)
        CLUSTERS[f"N4_t{int(tau * 100)}"] = (ocl, vcl)
    for rare in (0.03, 0.05, 0.10):
        rules[f"N5_r{int(rare * 100):02d}"] = (lambda q: lambda rows: norm.n5(rows, vocab, embed, q))(rare)
    return rules


# ---------- 채점 ----------

def idx(b):
    return int(round(b + 0.5))


def ties(s, picks):
    """고른 경계 중 강도가 그 클립 최솟값과 같은 것(봉우리가 없는데 순서로만 뽑힌 것)의 수."""
    lo = float(np.min(s))
    return sum(1 for d in picks for b in picks[d] if s[min(idx(b), len(s) - 1)] <= lo + 1e-9), sum(len(p) for p in picks.values())


def score_clip(v, rule):
    n = B.n_of(v)
    NORMED[(v, "nA")] = rule(_rows(v, "b120f"))
    NORMED[(v, "nB")] = rule(_rows(v, "rr"))
    sA, sB = np.asarray(B.luna_part(v, n, "nA"), float), np.asarray(B.luna_part(v, n, "nB"), float)
    pA, pB = B.peaks(sA, n), B.peaks(sB, n)
    orig = B.peaks(B.ref_score(v, n), n)
    tA, nA_ = ties(sA, pA); tB, nB_ = ties(sB, pB)
    def vsz(rows, f):
        return len({r.get(f) for r in rows})
    return dict(
        ceil=B.counts(pB, pA),                 # 정리한 다시 읽기 ↔ 정리한 기준 (주 지표)
        rand=B.random_counts(v, n, pA),        # 같은 개수 무작위 ↔ 정리한 기준
        keep=B.counts(pA, orig),               # 정리한 기준 ↔ 원래 기준(보존도)
        cross=B.counts(pB, orig),              # 정리한 다시 읽기 ↔ 원래 기준
        ties=(tA + tB, nA_ + nB_),
        vocab=dict(objA=vsz(NORMED[(v, "nA")], "object"), objB=vsz(NORMED[(v, "nB")], "object"),
                   verbA=vsz(NORMED[(v, "nA")], "verb"), verbB=vsz(NORMED[(v, "nB")], "verb")))


def regimes(c, vids):
    f = B.f1(c, vids)
    return {"sparse": B.regime(f, B.SPARSE), "dense": B.regime(f, B.DENSE), **{f"d{d}": f[d] for d in B.DENS}}


def boot(fn, vids):
    rng = random.Random(SEED)
    return [fn([rng.choice(vids) for _ in vids]) for _ in range(N_BOOT)]


def ci(arr):
    arr = np.asarray(arr, float)
    return [round(float(x), 4) for x in np.percentile(arr, [2.5, 97.5])]


def summarize(per, vids, base="N0"):
    out = {}
    for name, rows in per.items():
        r = {}
        for key in ("ceil", "rand", "keep", "cross"):
            c = {v: rows[v][key] for v in vids}
            pt = regimes(c, vids)
            bs = boot(lambda s: regimes(c, s), vids)
            r[key] = {k: dict(v=round(pt[k], 4), ci=ci([b[k] for b in bs])) for k in ("sparse", "d4", "dense")}
            r[key]["by_d"] = {f"d{d}": round(pt[f"d{d}"], 4) for d in B.DENS}
        t = sum(rows[v]["ties"][0] for v in vids); tot = sum(rows[v]["ties"][1] for v in vids)
        r["tie_share"] = round(t / tot, 4) if tot else None
        r["vocab_mean"] = {k: round(float(np.mean([rows[v]["vocab"][k] for v in vids])), 2) for k in ("objA", "objB", "verbA", "verbB")}
        if name != base:
            cb = {v: per[base][v]["ceil"] for v in vids}; cn = {v: rows[v]["ceil"] for v in vids}
            def delta(s):
                a, b = regimes(cn, s), regimes(cb, s)
                return {k: a[k] - b[k] for k in ("sparse", "d4", "dense")}
            pt = delta(vids); bs = boot(delta, vids)
            r["delta_vs_N0"] = {k: dict(v=round(pt[k], 4), ci=ci([b[k] for b in bs])) for k in ("sparse", "d4", "dense")}
        out[name] = r
    return out


def choose(summary):
    """사전 등록 5절: 가드(동점 비율 ≤ 0.05, 보존도 자세히 ≥ 0.6)를 지난 규칙 중 (듬성+자세히)/2 천장 최고. 0.005 안이면 단순한 쪽."""
    order = list(summary)
    ok = [k for k in order if k != "N0" and (summary[k]["tie_share"] or 0) <= 0.05 and summary[k]["keep"]["dense"]["v"] >= 0.6]
    if not ok:
        return None
    val = {k: (summary[k]["ceil"]["sparse"]["v"] + summary[k]["ceil"]["dense"]["v"]) / 2 for k in ok}
    best = max(val.values())
    return next(k for k in ok if val[k] >= best - 0.005)


def git(*args):
    return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True).stdout.strip()


def committed(path):
    return bool(git("log", "-1", "--format=%H", "--", str(path))) and not git("status", "--porcelain", "--", str(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("dev", "test"))
    a = ap.parse_args()
    dev = json.loads((HERE / "dev_clips.json").read_text(encoding="utf-8"))["clips"]
    vocab, ofreq, vfreq = dev_vocab(dev)
    rules = make_rules(vocab, ofreq, vfreq)
    if a.stage == "test":
        if not committed(HERE / "choice.json"):
            sys.exit("choice.json이 커밋되지 않았습니다. 개발 결과로 고르고 커밋한 뒤 시험을 실행합니다.")
        chosen = json.loads((HERE / "choice.json").read_text(encoding="utf-8"))["rule"]
        rules = {k: rules[k] for k in ("N0", chosen)} if chosen else {"N0": rules["N0"]}
        vids = B.split()["test"]
    else:
        vids = dev
    t0 = time.time()
    per = {name: {} for name in rules}
    for i, v in enumerate(vids):
        for name, rule in rules.items():
            per[name][v] = score_clip(v, rule)
        print(f"{i + 1}/{len(vids)} {v}", flush=True)
    out = HERE / "runs" / a.stage
    out.mkdir(parents=True, exist_ok=True)
    (out / "per_clip.json").write_text(json.dumps({k: {v: {kk: (vv if kk in ("ties", "vocab") else {str(d): list(x) for d, x in vv.items()})
                                                       for kk, vv in r.items()} for v, r in rows.items()} for k, rows in per.items()},
                                                  ensure_ascii=False), encoding="utf-8")
    summary = summarize(per, vids)
    res = dict(meta=dict(stage=a.stage, clips=len(vids), seconds=round(time.time() - t0, 1), luna_calls=0, code_commit=git("rev-parse", "HEAD"),
                         f5_bench_commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=F5, capture_output=True, text=True).stdout.strip(),
                         dev_vocab=dict(objects=len(ofreq), verbs=len(vfreq))),
               summary=summary)
    if a.stage == "dev":
        res["choice"] = choose(summary)
    out = HERE / "runs" / a.stage
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.stage == "dev":  # 규칙별 대표 낱말 묶음도 남긴다(사람이 읽고 확인)
        maps = {}
        for name, (o, c) in CLUSTERS.items():
                maps[name] = dict(object={k: v for k, v in o.map.items() if k != v}, verb={k: v for k, v in c.map.items() if k != v})
        (out / "cluster_maps.json").write_text(json.dumps(maps, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: dict(ceil_sparse=s["ceil"]["sparse"]["v"], ceil_dense=s["ceil"]["dense"]["v"], keep_dense=s["keep"]["dense"]["v"],
                              ties=s["tie_share"]) for k, s in summary.items()}, ensure_ascii=False, indent=1))
    print("choice", res.get("choice"))


if __name__ == "__main__":
    main()
