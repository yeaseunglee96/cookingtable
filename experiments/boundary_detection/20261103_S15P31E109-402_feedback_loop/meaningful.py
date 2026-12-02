"""4판 사후 분석(사전 등록 없음, S15P31E109-402): 후보들이 F1과 별개로 '말이 되게' 나누는지 본다. 새 모델 호출 없음.

1) 구간 겹침: 정답(404 A) 단계와 시간 기준 purity·coverage·NMI (경계 자리 오차에 둔감)
2) 임베딩 대비: 경계 앞뒤 10초 Gemma 평균 벡터의 코사인 거리 (KTS는 이 신호로 직접 나눠 유리)
3) 판독 물건 변화: 경계 앞뒤 6초 다수 object가 다른 비율 (370 판독 / r3 판독 두 가지)
무작위 = 같은 개수 경계를 고르게 무작위로 200번.

  python meaningful.py   → runs/dev10_v4_dense/meaningful.json
"""
import json, os, pathlib, random, sys
from collections import Counter
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import loop as L  # noqa: E402
from loop import WS, kts  # noqa: E402

R404 = WS / "S15P31E109-404-recipe/experiments/boundary_detection/20261103_S15P31E109-404_recipe_steps_ref"
L370 = next((p for p in (WS / "ai100_370", WS / "shared-data/ai100_370") if p.exists()), WS / "ai100_370") / ("experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f")
RUN = HERE / "runs/dev10_v4_dense"
READ3 = HERE / "runs/dev10_v4_read3"
VIDS = list(L.CLIPS)
NRAND = 200
REF = json.loads((R404 / "recipe_steps_ref.json").read_text(encoding="utf-8"))["clips"]


def starts_of(path):
    return [s["start"] for s in json.loads(path.read_text(encoding="utf-8"))["steps"][1:]]


def load(v):
    n = int(REF[v]["n"])
    feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
    bu = json.loads((HERE / "runs/dev10_v2_bu" / v / "result.json").read_text(encoding="utf-8"))
    P = {  # 구간 시작 초(정수). 경계는 시작-0.5
        "r3": starts_of(RUN / "r3" / v / "steps.json"),
        "s3": starts_of(RUN / "s3" / v / "steps.json"),
        "kts_d2": list(kts(feats, max(1, round(2 * len(feats) / 60)), L.CFG["min_len"])),
        "bu_group_v2": list(bu["coarse_noloop"]),
        "reread_B": starts_of(R404 / "runs/B" / v / "steps.json"),
    }
    ref = [int(round(b + 0.5)) for b in REF[v]["boundaries"]]
    l370 = {int(r["t"]): r for r in json.loads((L370 / v / "labels.json").read_text(encoding="utf-8"))}
    l3 = {}
    for r in json.loads((READ3 / v / "labels.json").read_text(encoding="utf-8")):
        for t in range(int(r["t"]), int(r["t"]) + 3):
            l3[t] = r
    obj = lambda d: [str((d.get(t) or {}).get("object") or "").lower().strip() for t in range(n)]
    return dict(n=n, feats=feats[:n], P=P, ref=ref, o370=obj(l370), or3=obj(l3))


def seg_ids(starts, n):
    return np.searchsorted(np.array(sorted(starts)), np.arange(n), side="right")


def overlap_stats(pred, ref, n):
    """purity·coverage 합(초)과 NMI 재료(혼동표)."""
    a, b = seg_ids(pred, n), seg_ids(ref, n)
    M = np.zeros((a.max() + 1, b.max() + 1))
    np.add.at(M, (a, b), 1)
    return M


def nmi(M):
    p = M / M.sum()
    pa, pb = p.sum(1), p.sum(0)
    nz = p > 0
    mi = (p[nz] * np.log(p[nz] / np.outer(pa, pb)[nz])).sum()
    h = lambda x: -(x[x > 0] * np.log(x[x > 0])).sum()
    d = (h(pa) + h(pb)) / 2
    return mi / d if d > 0 else 0.0


def contrast(starts, feats, w=10):
    out = []
    for s in starts:
        a, b = feats[max(0, s - w):s], feats[s:s + w]
        if len(a) < 3 or len(b) < 3:
            continue
        x, y = a.mean(0), b.mean(0)
        out.append(1 - x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9))
    return out


def objchange(starts, objs, w=6):
    out = []
    for s in starts:
        a = [o for o in objs[max(0, s - w):s] if o]
        b = [o for o in objs[s:s + w] if o]
        if not a or not b:
            continue
        out.append(Counter(a).most_common(1)[0][0] != Counter(b).most_common(1)[0][0])
    return out


def rand_starts(rng, k, n):
    return sorted(set(rng.randint(1, n - 1) for _ in range(k)))


def per_clip(D, starts):
    n = D["n"]
    M = overlap_stats(starts, D["ref"], n)
    return dict(pur=M.max(1).sum(), cov=M.max(0).sum(), n=n, M=M, k=len(starts),
                con=contrast(starts, D["feats"]), c370=objchange(starts, D["o370"]), cr3=objchange(starts, D["or3"]),
                tp={t: L.match([s - 0.5 for s in starts], [r - 0.5 for r in D["ref"]], t) for t in (2.0, 5.0, 10.0, 20.0)},
                nref=len(D["ref"]))


def agg(rows):
    n = sum(r["n"] for r in rows)
    pur, cov = sum(r["pur"] for r in rows) / n, sum(r["cov"] for r in rows) / n
    k, nr = sum(r["k"] for r in rows), sum(r["nref"] for r in rows)
    out = dict(k=k, purity=pur, coverage=cov, seg_f=2 * pur * cov / (pur + cov),
               nmi=float(np.average([nmi(r["M"]) for r in rows], weights=[r["n"] for r in rows])),
               contrast=float(np.mean(sum((r["con"] for r in rows), []))),
               objchg370=float(np.mean(sum((r["c370"] for r in rows), []))),
               objchg_r3=float(np.mean(sum((r["cr3"] for r in rows), []))))
    for t in (2.0, 5.0, 10.0, 20.0):
        tp = sum(r["tp"][t] for r in rows)
        p, rc = tp / max(1, k), tp / max(1, nr)
        out[f"tol{t:g}"] = dict(P=p, R=rc, F1=2 * tp / max(1, k + nr))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    data = {v: load(v) for v in VIDS}
    names = list(data[VIDS[0]]["P"])
    rows = {nm: {v: per_clip(data[v], data[v]["P"][nm]) for v in VIDS} for nm in names}
    rows["ref_A_self"] = {v: per_clip(data[v], data[v]["ref"]) for v in VIDS}  # 신호 지표의 정답 자체 값
    rand = {}
    for nm in names + ["ref_A_self"]:
        reps = []
        for i in range(NRAND):
            rng = random.Random(f"m|{nm}|{i}")
            reps.append(agg([per_clip(data[v], rand_starts(rng, rows[nm][v]["k"], data[v]["n"])) for v in VIDS]))
        rand[nm] = {key: (float(np.mean([r[key] for r in reps])) if not isinstance(reps[0][key], dict)
                          else {kk: float(np.mean([r[key][kk] for r in reps])) for kk in reps[0][key]})
                    for key in reps[0]}
    res = {nm: dict(real=agg(list(rows[nm].values())), rand=rand[nm]) for nm in rows}
    # 클립 부트스트랩: (실제 − 무작위) 차이를 후보끼리 비교
    rng = np.random.default_rng(20261104)
    rand_clip = {}  # 클립별 무작위 기대값(seg_f, nmi)
    for nm in names:
        for v in VIDS:
            vals = []
            for i in range(50):
                r = random.Random(f"c|{nm}|{v}|{i}")
                vals.append(agg([per_clip(data[v], rand_starts(r, rows[nm][v]["k"], data[v]["n"]))]))
            rand_clip[(nm, v)] = {m: float(np.mean([x[m] for x in vals])) for m in ("seg_f", "nmi", "contrast", "objchg370", "objchg_r3")}
    lift = lambda nm, vs, m: agg([rows[nm][v] for v in vs])[m] - np.mean([rand_clip[(nm, v)][m] for v in vs])
    boots = {}
    for m in ("seg_f", "nmi", "contrast", "objchg370", "objchg_r3"):
        for nm in names:
            bs = [lift(nm, [VIDS[i] for i in rng.integers(0, 10, 10)], m) for _ in range(500)]
            boots[f"{nm} 무작위 대비 | {m}"] = dict(v=round(lift(nm, VIDS, m), 4), ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])
        for a in ("r3", "s3", "bu_group_v2"):
            bs = []
            for _ in range(500):
                s = [VIDS[i] for i in rng.integers(0, 10, 10)]
                bs.append(lift(a, s, m) - lift("kts_d2", s, m))
            boots[f"{a} − kts_d2 (무작위 보정) | {m}"] = dict(v=round(lift(a, VIDS, m) - lift("kts_d2", VIDS, m), 4),
                                                         ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])
    out = RUN / "meaningful.json"
    out.write_text(json.dumps(dict(results=res, boots=boots), ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for nm, d in res.items():
        r, q = d["real"], d["rand"]
        print(f"{nm:12s} k={r['k']:4d} purity {r['purity']:.3f}({q['purity']:.3f}) cov {r['coverage']:.3f}({q['coverage']:.3f}) "
              f"segF {r['seg_f']:.3f}({q['seg_f']:.3f}) NMI {r['nmi']:.3f}({q['nmi']:.3f}) con {r['contrast']:.4f}({q['contrast']:.4f}) "
              f"obj370 {r['objchg370']:.3f}({q['objchg370']:.3f}) objr3 {r['objchg_r3']:.3f}({q['objchg_r3']:.3f})")
        print("   " + " ".join(f"±{t}: P{r[f'tol{t}']['P']:.2f} R{r[f'tol{t}']['R']:.2f} F{r[f'tol{t}']['F1']:.2f}(무{q[f'tol{t}']['F1']:.2f})" for t in ("2", "5", "10", "20")))
    for k, d in boots.items():
        print(k, d)


if __name__ == "__main__":
    main()
