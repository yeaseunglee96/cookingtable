"""듬성 경계 정의별로 두 Luna 판독(기준 b120f, 다시 읽기 rr)의 경계 일치도를 잰다. 정의는 preregistration.md.

  python stage.py s4 dev|test     S4-LLM 호출(판독마다 1회, 개발은 기준 판독 진단 1회 추가) → runs/s4/<판독>/<클립>/s4.json
  python stage.py score dev|test  모든 정의 채점 → runs/<단계>/results.json (test는 choice.json이 커밋된 뒤에만)
경계 표기는 375 lab.pick과 같다: i-0.5 = 초 i-1과 i 사이.
"""
from __future__ import annotations

import json
import pathlib
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
WS = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace")
SHARED = WS / "shared-data"
F5 = WS / "S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark"
sys.path.insert(0, str(F5))
import bench  # noqa: E402

lab, ev, sc, match = bench.lab, bench.ev, bench.sc, bench.match_boundaries
KINDS = {"base": "b120f", "rr": "rr"}
DS = (1, 2, 4)
SPARSE = (1, 2)
TOL = 2.0
SEED = 20261102
N_RANDOM = 200
N_BOOT = 2000
FINE = 12
TAUS = (0, 5, 10, 20)
MS = (5, 10, 20)


def k_of(d, n):
    return max(1, round(d * n / 60))


def f5_head():
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=F5, capture_output=True, text=True).stdout.strip()


def clips(stage):
    sp = bench.split()
    if stage == "test":
        return list(sp["test"])
    done = {p.parent.name for p in (F5 / "runs/luna_rr_dev").glob("*/labels.json")}
    return [v for v in sp["dev"] if v in done]


_C = {}


def rows(v, n, kind):
    return ev.dense(lab.luna_rows(v, KINDS[kind]), n)[:n]


def strength(v, n, kind):
    key = ("s", v, kind)
    if key not in _C:
        _C[key] = np.asarray(bench.luna_part(v, n, KINDS[kind]), float)
    return _C[key]


# ---------- 정의 ----------

def cur(v, n, kind, k):
    return lab.pick(strength(v, n, kind), k, gap=2, dur=n)


def fill_rank(cands, k, n, backup):
    """cands: 우선순위 순서의 경계(i-0.5). 2초 억제·끝 1초 제외로 k개, 모자라면 backup(CUR 봉우리)으로 채운다."""
    out = []
    for c in list(cands) + list(backup):
        if len(out) >= k:
            break
        if not (1.0 < c < n - 1.0):
            continue
        if all(abs(c - o) >= 2 for o in out):
            out.append(c)
    return sorted(out)


# 376 hier.py agg_order·seg_feat를 그대로 옮김(내용 = 구간 평균 CLIP 영상 임베딩 + 구간 평균 라벨 글 임베딩)
def seg_feat(e, t, a, b):
    x = e[a:b].mean(0); y = t[a:b].mean(0)
    return x / (np.linalg.norm(x) + 1e-9), y / (np.linalg.norm(y) + 1e-9)


def agg_order(s, e, t, n, tau):
    fine = lab.pick(s, max(1, round(FINE * n / 60)), dur=n)
    edges = [0] + [int(c + 0.5) for c in fine] + [n]
    removed = []
    while len(edges) > 2:
        best, bi = None, None
        for i in range(1, len(edges) - 1):
            a, m, b = edges[i - 1], edges[i], edges[i + 1]
            fa, ga = seg_feat(e, t, a, m); fb, gb = seg_feat(e, t, m, b)
            dist = (1 - fa @ fb) + (1 - ga @ gb)
            short = min(m - a, b - m)
            cost = dist * (min(1.0, short / tau) if tau else 1.0)
            if best is None or cost < best:
                best, bi = cost, i
        removed.append(edges[bi] - 0.5)
        edges.pop(bi)
    return fine, removed


def agg_picks(fine, removed, k):
    drop = set(removed[:max(0, len(fine) - k)])
    return [c for c in fine if c not in drop]


def content(v, n, kind):
    import zeroshot
    e = lab.emb(bench.B16, v)[:n].astype(np.float64)
    if len(e) < n:
        e = np.vstack([e, np.repeat(e[-1:], n - len(e), 0)])
    txt = [f"{r.get('verb') or ''} {r.get('object') or ''}".strip() or "nothing" for r in rows(v, n, kind)]
    return e, np.asarray(zeroshot.text_embed(txt)[:n], np.float64)


def obj_runs(v, n, kind, m):
    """대상 라벨이 같은 초를 잇고, m초보다 짧은 구간을 이웃(같은 대상이면 그쪽, 아니면 긴 쪽)에 흡수. 반환 [(시작, 끝(미포함), 대상)]."""
    objs = [(r.get("object") or "none") for r in rows(v, n, kind)]
    runs = []
    for i, o in enumerate(objs):
        if runs and runs[-1][2] == o:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1, o])
    while len(runs) > 1:
        j = min(range(len(runs)), key=lambda i: (runs[i][1] - runs[i][0], i))
        if runs[j][1] - runs[j][0] >= m:
            break
        L = runs[j - 1] if j > 0 else None
        R = runs[j + 1] if j + 1 < len(runs) else None
        if L and R and L[2] == R[2]:  # 양쪽 같은 대상이면 셋을 하나로
            L[1] = R[1]; del runs[j:j + 2]; continue
        tgt = L if R is None else R if L is None else (L if L[2] == runs[j][2] else R if R[2] == runs[j][2] else (L if L[1] - L[0] >= R[1] - R[0] else R))
        if tgt is L:
            L[1] = runs[j][1]
        else:
            R[0] = runs[j][0]
        del runs[j]
        merged = []  # 흡수 뒤 이웃이 같은 대상이 되면 잇는다
        for r in runs:
            if merged and merged[-1][2] == r[2]:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        runs = merged
    return runs


def obj_bounds(runs):
    nat = [r[0] - 0.5 for r in runs[1:]]
    rank = sorted(range(1, len(runs)), key=lambda i: -min(runs[i - 1][1] - runs[i - 1][0], runs[i][1] - runs[i][0]))
    return nat, [runs[i][0] - 0.5 for i in rank]


def s4_path(kind, v, rep=0):
    return HERE / "runs" / "s4" / (kind if rep == 0 else f"{kind}_rep{rep}") / v / "s4.json"


def s4_bounds(v, n, kind, rep=0):
    """S4-LLM 응답 t(새 구간이 시작하는 초) → 경계 t-0.5. 반환 {층: [경계]}."""
    p = s4_path(kind, v, rep)
    r = json.loads(p.read_text(encoding="utf-8"))
    out = {1: [], 2: [], 3: []}
    for b in r["boundaries"]:
        t = int(round(b["t"]))
        if 1 <= t < n:
            out[min(3, max(1, int(b["level"])))].append(t - 0.5)
    return {lv: sorted(set(x)) for lv, x in out.items()}


def definitions(v, n, kind, s4rep=0):
    """{정의 이름: {"fixed": {d: [경계]}, "native": [경계] 또는 None}}"""
    s = strength(v, n, kind)
    K = {d: k_of(d, n) for d in DS}
    D = {"CUR": {"fixed": {d: cur(v, n, kind, K[d]) for d in DS}, "native": None}}
    si = lambda c: s[int(c + 0.5)] if int(c + 0.5) < n else 0.0  # noqa: E731
    backup = sorted(cur(v, n, kind, k_of(FINE, n)), key=lambda c: -si(c))  # 채움용: CUR 세밀 봉우리를 강도 순으로
    e, t = content(v, n, kind)
    for tau in TAUS:
        fine, removed = agg_order(s, e, t, n, tau)
        D[f"AGG_t{tau}"] = {"fixed": {d: agg_picks(fine, removed, K[d]) for d in DS}, "native": None}
    for m in MS:
        nat, ranked = obj_bounds(obj_runs(v, n, kind, m))
        D[f"OBJ_m{m}"] = {"fixed": {d: fill_rank(ranked, K[d], n, backup) for d in DS},
                          "native": [c for c in nat if 1.0 < c < n - 1.0]}
    if s4_path(kind, v, s4rep).exists():
        lv = s4_bounds(v, n, kind, s4rep)
        ranked = [c for L in (1, 2, 3) for c in sorted(lv[L], key=lambda c: -si(c))]
        D["S4L"] = {"fixed": {d: fill_rank(ranked, K[d], n, backup) for d in DS},
                    "native": [c for c in lv[1] if 1.0 < c < n - 1.0]}
    return D


# ---------- 채점 ----------

def count(a, b):
    return (len(match(list(a), list(b), TOL)), len(a), len(b))


def rand_tp(v, tag, n, kpred, ref):
    rng = random.Random(f"{SEED}|{v}|{tag}")
    if n <= 2 or kpred == 0:
        return 0.0
    return float(np.mean([len(match(sorted(rng.uniform(1.0, n - 1.0) for _ in range(kpred)), list(ref), TOL)) for _ in range(N_RANDOM)]))


def f1(c, vids):
    tp = sum(c[v][0] for v in vids); p = sum(c[v][1] for v in vids); r = sum(c[v][2] for v in vids)
    return 2 * tp / (p + r) if p + r else float("nan")


def summarize(C, R, vids, density):
    """C[정의][단계 이름][클립] = (tp, 다시 읽기 수, 기준 판독 수). R은 같은 모양의 무작위."""
    def stat(sample):
        out = {}
        for name in C:
            row = {}
            for tag in C[name]:
                if tag.startswith("d") or tag == "native":
                    row[tag] = f1(C[name][tag], sample)
                    row[f"rand_{tag}"] = f1(R[name][tag], sample)
            if all(f"d{d}" in row for d in SPARSE):
                row["sparse"] = float(np.mean([row[f"d{d}"] for d in SPARSE]))
                row["rand_sparse"] = float(np.mean([row[f"rand_d{d}"] for d in SPARSE]))
            for tag in ("sparse", "d4", "native"):
                if tag in row:
                    row[f"kappa_{tag}"] = (row[tag] - row[f"rand_{tag}"]) / (1 - row[f"rand_{tag}"])
                    if name != "CUR" and tag != "native" and tag in out.get("CUR", {}):
                        row[f"diff_cur_{tag}"] = row[tag] - out["CUR"][tag]
            out[name] = row
        return out
    point = stat(vids)
    rng = random.Random(SEED)
    boots = [stat([rng.choice(vids) for _ in vids]) for _ in range(N_BOOT)]
    table = {}
    for name, row in point.items():
        table[name] = {}
        for key, val in row.items():
            arr = np.array([b[name][key] for b in boots], float)
            arr = arr[np.isfinite(arr)]
            table[name][key] = dict(v=round(val, 4), ci=[round(float(x), 4) for x in np.percentile(arr, [2.5, 97.5])])
        table[name]["per_min"] = density[name]
    return table


def score(stage):
    vids = clips(stage)
    if stage == "test":
        choice = json.loads((HERE / "choice.json").read_text(encoding="utf-8"))
    t0 = time.time()
    C, R, dens = {}, {}, {}
    pairs = [("base", 0, "rr", 0)]
    if stage == "dev":
        pairs.append(("base", 0, "base", 1))  # 진단: 같은 글을 S4-LLM에 두 번
    tot_min = 0.0
    for i, v in enumerate(vids):
        n = bench.n_of(v)
        tot_min += n / 60
        Db, Dr = definitions(v, n, "base"), definitions(v, n, "rr")
        for name in Db:
            if name not in Dr:
                continue
            C.setdefault(name, {}); R.setdefault(name, {}); dens.setdefault(name, {"base": 0, "rr": 0})
            for d in DS:
                tag = f"d{d}"
                C[name].setdefault(tag, {})[v] = count(Dr[name]["fixed"][d], Db[name]["fixed"][d])
                R[name].setdefault(tag, {})[v] = (rand_tp(v, f"{name}|{d}", n, len(Dr[name]["fixed"][d]), Db[name]["fixed"][d]),
                                                  len(Dr[name]["fixed"][d]), len(Db[name]["fixed"][d]))
            if Db[name]["native"] is not None:
                C[name].setdefault("native", {})[v] = count(Dr[name]["native"], Db[name]["native"])
                R[name].setdefault("native", {})[v] = (rand_tp(v, f"{name}|nat", n, len(Dr[name]["native"]), Db[name]["native"]),
                                                       len(Dr[name]["native"]), len(Db[name]["native"]))
                dens[name]["base"] += len(Db[name]["native"]); dens[name]["rr"] += len(Dr[name]["native"])
        if stage == "dev" and s4_path("base", v, 1).exists():
            D2 = definitions(v, n, "base", s4rep=1)
            C.setdefault("S4L_self", {}); R.setdefault("S4L_self", {})
            for d in DS:
                tag = f"d{d}"
                C["S4L_self"].setdefault(tag, {})[v] = count(D2["S4L"]["fixed"][d], Db["S4L"]["fixed"][d])
                R["S4L_self"].setdefault(tag, {})[v] = (rand_tp(v, f"S4L_self|{d}", n, len(D2["S4L"]["fixed"][d]), Db["S4L"]["fixed"][d]),
                                                        len(D2["S4L"]["fixed"][d]), len(Db["S4L"]["fixed"][d]))
            C["S4L_self"].setdefault("native", {})[v] = count(D2["S4L"]["native"], Db["S4L"]["native"])
            R["S4L_self"].setdefault("native", {})[v] = (rand_tp(v, "S4L_self|nat", n, len(D2["S4L"]["native"]), Db["S4L"]["native"]),
                                                         len(D2["S4L"]["native"]), len(Db["S4L"]["native"]))
        print(f"{i + 1}/{len(vids)} {v} n={n}", flush=True)
    full = {name: [v for v in vids if all(v in C[name][t] for t in C[name])] for name in C}
    common = [v for v in vids if all(v in full[name] for name in C if name != "S4L_self")]
    for name in list(C):  # 모든 정의를 같은 클립 집합에서 비교(S4-LLM 실패 클립이 있으면 빠짐)
        for tag in C[name]:
            C[name][tag] = {v: C[name][tag][v] for v in common if v in C[name][tag]}
            R[name][tag] = {v: R[name][tag][v] for v in common if v in R[name][tag]}
    density = {name: {k: round(x / tot_min, 3) for k, x in dd.items()} for name, dd in dens.items()}
    for name in C:
        density.setdefault(name, None)
    table = summarize({k: C[k] for k in C if k != "S4L_self"}, R, common, density)
    if "S4L_self" in C:
        sv = [v for v in common if v in C["S4L_self"]["d1"]]
        table["S4L_self"] = summarize({"S4L_self": C["S4L_self"]}, {"S4L_self": R["S4L_self"]}, sv, {"S4L_self": None})["S4L_self"]
        table["S4L_self"]["clips"] = len(sv)
    meta = dict(stage=stage, clips=len(common), clip_ids=common, dropped=[v for v in vids if v not in common], seconds=round(time.time() - t0, 1),
                f5_head=f5_head(), code_commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip(),
                kinds=KINDS, choice=(choice if stage == "test" else None))
    out = HERE / "runs" / stage
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(dict(meta=meta, table=table), ensure_ascii=False, indent=1), encoding="utf-8")
    for name, row in table.items():
        print(name, {k: row[k]["v"] for k in ("sparse", "rand_sparse", "kappa_sparse", "diff_cur_sparse", "d4", "native", "kappa_native") if k in row}, row.get("per_min"))


# ---------- S4-LLM 호출 ----------

def s4_call(v, kind, rep):
    import s4_llm as s4
    p = s4_path(kind, v, rep)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    n = bench.n_of(v)
    prompt = s4.PROMPT.format(dur=n, log=s4.log_text(v, n, KINDS[kind]))
    val, rec = None, None
    for attempt in range(2):
        val, rec = s4.rl.ask(p.parent / f"call_try{attempt}", prompt, [])
        if val and isinstance(val.get("boundaries"), list):
            break
    b = [dict(t=float(r["t"]), level=int(r.get("level", 3))) for r in (val or {}).get("boundaries", [])
         if isinstance(r, dict) and isinstance(r.get("t"), (int, float))]
    out = dict(boundaries=b, usage=rec.get("usage"), elapsed_s=rec["elapsed_s"], ok=bool(val), attempts=attempt + 1,
               requested_model=s4.rl.MODEL, actual_model=None)
    if out["ok"]:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def run_s4(stage, workers=6):
    vids = clips(stage)
    jobs = [(v, "base", 0) for v in vids] + [(v, "rr", 0) for v in vids]
    if stage == "dev":
        jobs += [(v, "base", 1) for v in vids]
    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda j: (j, s4_call(*j)), jobs))
    tot = {k: sum(((r["usage"] or {}).get(k) or 0) for _, r in res) for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
    tot.update(stage=stage, jobs=len(jobs), failed=[f"{j[1]}{'_rep' + str(j[2]) if j[2] else ''}/{j[0]}" for j, r in res if not r["ok"]],
               calls=sum(r.get("attempts", 1) for _, r in res), wall_s=round(time.time() - t0))
    out = HERE / "runs" / "s4" / f"receipt_{stage}_{time.strftime('%Y%m%dT%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(tot, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(tot, ensure_ascii=False))


def committed(path):
    st = subprocess.run(["git", "status", "--porcelain", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    lg = subprocess.run(["git", "log", "-1", "--format=%H", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    return bool(lg) and not st


if __name__ == "__main__":
    bench.setup(SHARED)
    sys.path.insert(0, str(bench.BD / "20261102_S15P31E109-375_s1_strength"))
    cmd, stage = sys.argv[1], sys.argv[2]
    if cmd == "s4":
        run_s4(stage)
    else:
        if stage == "test" and not committed(HERE / "choice.json"):
            sys.exit("choice.json이 커밋되지 않았습니다.")
        score(stage)
