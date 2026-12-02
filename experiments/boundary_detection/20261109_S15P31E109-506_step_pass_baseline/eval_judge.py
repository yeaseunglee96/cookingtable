"""화면 판단기를 고정 시간표와 비교한다(모델 호출 없음). python eval_judge.py <주석 폴더> <결과 폴더> → runs/judge.json
2회 연속 예 확률 ≥ θ이면 통과. 끝 + 60초까지 없으면 대기 60초. θ는 레시피 4분할 교차 맞춤으로 조기 통과 목표에 맞춘다.
"""
import collections, json, pathlib, random, sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent; D = pathlib.Path(sys.argv[1]); R = pathlib.Path(sys.argv[2])
STEPS = json.loads((HERE / "steps72.json").read_text(encoding="utf-8")); Q = {q["q"]: q for q in json.loads((HERE / "pod/queries.json").read_text(encoding="utf-8"))}
c = json.loads((D / "annotation_json/complete_step_annotations.json").read_text(encoding="utf-8"))
tr = [dict(person=r["person_id"], key=(r["activity_id"], s["step_id"]), d=s["end_time"] - s["start_time"]) for r in c.values() for s in r["steps"] if s.get("start_time", -1) >= 0 and s["end_time"] > s["start_time"] and not s.get("has_errors")]
TH = np.round(np.arange(.02, .995, .02), 2); FOLD = {a: i % 4 for i, a in enumerate(random.Random(20261109).sample(sorted({s["activity"] for s in STEPS}), len({s["activity"] for s in STEPS})))}


def table(s, q):
    v = [x["d"] for x in tr if x["key"] == (s["activity"], s["step_id"]) and x["person"] != s["person"]]
    return float(np.quantile(v, q)) if len(v) >= 5 else None


def decide(seq, th, end):
    """seq: (t, p) 시간 순. 2회 연속 p ≥ θ인 둘째 시점이 통과 시각."""
    for (t0, a), (t1, b) in zip(seq, seq[1:]):
        if a is not None and b is not None and a >= th and b >= th:
            return t1
    return end + 60


def summ(rows):
    e = [t < end for t, end, _ in rows]; w = [t - end for t, end, _ in rows if t >= end]
    return float(np.mean(e)), float(np.median(w)) if w else None


def boot(fa, A, n=2000):
    acts = sorted(A); rng = random.Random(20261109); out = []
    for _ in range(n):
        out.append(fa([x for a in (rng.choice(acts) for _ in acts) for x in A[a]]))
    return out


def run(name, only300):
    P = {}
    for l in (R / f"{name}.jsonl").read_text().splitlines():
        r = json.loads(l); q = Q[r["q"]]; P.setdefault(q["sid"], []).append((q["t"], r["p"]))
    S = [s for s in STEPS if s["sid"] in P]
    if only300:
        S = [s for s in S if any(Q[k]["in300"] and Q[k]["sid"] == s["sid"] for k in [f"{s['sid']}@0"] if k in Q)]
    miss = sum(1 for s in S for _, p in P[s["sid"]] if p is None); tot = sum(len(P[s["sid"]]) for s in S); clean = [s for s in S if not s["err"]]
    seq = {s["sid"]: sorted(P[s["sid"]]) for s in S}; res = dict(steps=len(S), clean=len(clean), queries=tot, unparsed=miss)
    for qn, q in (("90", .9), ("95", .95)):
        tb = [(s, table(s, q)) for s in clean]; tb = [(s, T) for s, T in tb if T is not None]; TAB = [(s["start"] + T, s["end"], s["activity"]) for s, T in tb]; target, wait0 = summ(TAB)
        V, by = [], collections.defaultdict(list)
        for s, _ in tb:
            pass
        ids = [s for s, _ in tb]; picks = {}
        for f in range(4):
            fit = [s for s in ids if FOLD[s["activity"]] != f]
            best = min(TH, key=lambda th: (abs(summ([(decide(seq[s["sid"]], th, s["end"]), s["end"], s["activity"]) for s in fit])[0] - target), -float(th)))
            picks[f] = float(best)
            for s in ids:
                if FOLD[s["activity"]] == f:
                    T = decide(seq[s["sid"]], best, s["end"]); V.append((T, s["end"], s["activity"]))
        tabby, mby = collections.defaultdict(list), collections.defaultdict(list)
        for x in TAB:
            tabby[x[2]].append(x)
        for x in V:
            mby[x[2]].append(x)
        e, w = summ(V); acts = sorted(set(tabby) & set(mby)); rng = random.Random(20261109); diffs = []
        for _ in range(2000):
            bs = [rng.choice(acts) for _ in acts]; m = summ([x for a in bs for x in mby[a]]); t = summ([x for a in bs for x in tabby[a]]); diffs.append((m[1] or 60) - (t[1] or 60))
        diffs.sort()
        res[f"at_{qn}"] = dict(table_premature=round(target, 4), table_wait=round(wait0, 1), model_premature=round(e, 4), model_wait=round(w, 1) if w is not None else None, wait_diff_ci95=[round(diffs[50], 1), round(diffs[1949], 1)], passed=bool(diffs[1949] < 0 and e <= target + .02), thetas=picks, never_passed=round(float(np.mean([x[0] >= x[1] + 60 for x in V])), 3))
    if not only300:
        for lab_, f in (("technique", "Technique Error"), ("timing", "Timing Error"), ("order", "Order Error")):
            sub = [s for s in S if f in s["tags"]]
            if sub:
                th = np.mean([res["at_90"]["thetas"][k] for k in res["at_90"]["thetas"]]); e2, w2 = summ([(decide(seq[s["sid"]], th, s["end"]), s["end"], s["activity"]) for s in sub]); res[lab_] = dict(n=len(sub), premature=round(e2, 4), wait=round(w2, 1) if w2 is not None else None)
    return res


out = {}
for n, o in (("qwen2b", False), ("qwen9b", False), ("gemmae4b", False), ("gemma31b", True)):
    if (R / f"{n}.jsonl").exists():
        out[n] = run(n, o); print(n, json.dumps(out[n], ensure_ascii=False), flush=True)
(HERE / "runs").mkdir(exist_ok=True); (HERE / "runs" / "judge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
