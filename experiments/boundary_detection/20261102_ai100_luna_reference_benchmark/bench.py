"""AI100 129클립에서 "Luna 1초 판독 기준"을 경계 방법들이 얼마나 재현하는지 잰다(새 Luna 호출 0회).

정의는 preregistration.md. 실행 단계:
  python bench.py ref    기준 경계(라벨만)와 위·아래 기준을 계산해 runs/ref/에 저장한다. S1 임베딩이 필요 없다.
  python bench.py dev    개발 101클립에서 각 방법의 설정 후보를 채점하고 runs/dev/에 저장한다.
  python bench.py test   choice.json이 커밋된 뒤에만 시험 20클립에 한 번 적용한다.
경로는 --shared(기본: 작업 폴더/shared-data)로 바꾼다. 375 lab.ROOT 같은 고정 경로는 여기서 덮어쓴다.
"""
import argparse
import json
import os
import pathlib
import random
import subprocess
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
BD = HERE.parent
WS = HERE.parents[3]  # robotable_hj_workspace
sys.path.insert(0, str(BD / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import scorers as sc  # noqa: E402
import evaluate_runs as ev  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

DENS = (1, 2, 4, 6, 8, 12)
SPARSE, DENSE = (1, 2), (6, 8, 12)
TOL = 2.0
SEED = 20261102
N_RANDOM = 200
N_BOOT = 2000
B16 = "ViT-B-16_laion2b_s34b_b88k"
A370_REL = "ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel"
E3_REL = "20261102_S15P31E109-376_luna_call_reduction/runs"
SIM = {}  # 개발 세트용 3초마다 흉내 라벨(kind "sim3")
_full_rows = lab.luna_rows


def setup(shared):
    shared = pathlib.Path(shared)
    lab.ROOT = WS
    lab.WORK = shared / "ai100"  # emb/<모델>/<클립>.npy (c0가 만든 공용 자료)
    a370 = shared / A370_REL
    lab.LUNA_RUNS["b120f"].append((str(a370 / "runs"), ("ai100_b120w448_v4f",)))
    lab.LUNA_RUNS["b72"] = [(str(a370 / "runs"), ("ai100_b72w448",))]
    lab.LUNA_RUNS["g4"] = [(str(a370 / "runs"), ("ai100_g4x4c240b128",))]
    lab.LUNA_RUNS["e3"] = [(E3_REL, ("ai100_b120w448_v4f_e3",)), (str(HERE / "runs"), ("luna_e3_dev",))]  # 실제 3초마다 판독
    lab.LUNA_RUNS["rr"] = [(str(HERE / "runs"), ("luna_rr_test", "luna_rr_dev"))]  # 기준과 같은 설정으로 다시 읽기(2판 위쪽 기준 주 값)
    lab.luna_rows = lambda vid, kind="b18": SIM[vid] if kind == "sim3" else _full_rows(vid, kind)
    return a370


def split():
    return json.loads((HERE / "split.json").read_text(encoding="utf-8"))


# ---------- 강도 ----------

def n_of(v):
    """클립 길이(초) = 370 120장 판독의 라벨 초 수. 기준이 임베딩 유무와 상관없이 같도록 이것으로 고정한다."""
    return len(_full_rows(v, "b120f"))


def fit(s, n):
    s = np.asarray(s, float)
    return s[:n] if len(s) >= n else np.concatenate([s, np.full(n - len(s), s[-1] if len(s) else 0.0)])


def s1_cos(v, n, w):
    return fit(sc.cos_change(lab.emb(B16, v), w), n)


def luna_part(v, n, kind, lam=2.0, text=True):
    """375 run_iter.lfuse에서 S1 항을 뺀 부분: 라벨(대상·행위) 바뀜 + 라벨 글 의미 거리."""
    s = lam * 3 * (sc.smooth(lab.luna_change(v, n, "object", kind), 3) + 0.5 * sc.smooth(lab.luna_change(v, n, "action", kind), 3))
    if text:
        import zeroshot as zs  # CLIP 글 인코더(torch·open_clip·GPU)가 필요하다
        s = s + sc.zn(zs.luna_text_change(v, n, kind, "obj", 2)) + sc.zn(zs.luna_text_change(v, n, kind, "vo", 2))
    return s


def ref_score(v, n):
    """주 기준: Luna 120장 1초 판독 라벨만(S1 없음)."""
    return luna_part(v, n, "b120f")


def ref376_score(v, n):
    """참고 기준(376 방식, 순환 있음): 375 최종 결합 = S1(CLIP B/16 창 3초) + 라벨 부분."""
    return sc.zn(s1_cos(v, n, 3)) + luna_part(v, n, "b120f")


def sim3_rows(v, n):
    rows = ev.dense(_full_rows(v, "b120f"), n)
    keep = set(range(0, n, 3)) | {n - 1}
    return [rows[t] for t in sorted(keep) if t < len(rows)]


def s1_fill(rows, n, s):
    """376 sim.fill_s1과 같다: 이웃 판독 a<b의 라벨이 다르면 바뀜을 a~b 사이 S1 최고점에 둔다."""
    byt = {int(r["t"]): r for r in ev.dense(rows, n)}
    pts = sorted({int(r["t"]) for r in rows if int(r["t"]) < n})
    out = [None] * n
    for t in range(0, pts[0]):
        out[t] = byt[pts[0]]
    for a, b in zip(pts, pts[1:]):
        cut = b
        if f"{byt[a].get('verb')}|{byt[a].get('object')}" != f"{byt[b].get('verb')}|{byt[b].get('object')}" and b - a > 1:
            cut = a + 1 + int(np.argmax(s[a + 1:b + 1]))
        for t in range(a, b):
            out[t] = byt[a] if t < cut else byt[b]
    for t in range(pts[-1], n):
        out[t] = byt[pts[-1]]
    return [{**r, "t": t} for t, r in enumerate(out)]


def three_sec(v, n, s1w, fill, real):
    """3초마다 Luna 판독 + S1 결합. 개발은 1초 라벨에서 3초마다만 남긴 흉내, 시험은 376 실제 3초마다 판독."""
    rows = _full_rows(v, "e3") if real else sim3_rows(v, n)
    s1 = s1_cos(v, n, 3)
    SIM[v] = s1_fill(rows, n, s1) if fill == "s1" else ev.dense(rows, n)
    s = luna_part(v, n, "sim3")
    return s + s1w * sc.zn(s1) if s1w else s


def kts271_all(feats, max_k, min_len):
    """2판: 271 실험(20261028_S15P31E109-271_kts_repetition/run.py)의 코사인 KTS. 절단 수 0..max_k 결과를 한 번에 얻는다."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("kts271", BD / "20261028_S15P31E109-271_kts_repetition" / "run.py")
    if "kts271" not in sys.modules:
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); sys.modules["kts271"] = mod
    cuts_by, _ = sys.modules["kts271"].kts_all_counts(feats, max_k, min_len)
    return cuts_by


def kts271_peaks(feats, n, min_len):
    cuts_by = kts271_all(feats, max(k_of(d, n) for d in DENS), min_len)
    out = {}
    for d in DENS:
        k = min(k_of(d, n), max(cuts_by))  # 짧은 클립은 가능한 최대 절단 수
        out[d] = [j - 0.5 for j in cuts_by[k]]
    return out


# ---------- 채점 ----------

def k_of(d, n):
    return max(1, round(d * n / 60))


def peaks(s, n):
    return {d: lab.pick(np.asarray(s, float), k_of(d, n), gap=2, dur=n) for d in DENS}


def counts(pred, ref):
    """{d: (tp, 예측 수, 기준 수)}"""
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


def f1(c, vids):
    res = {}
    for d in DENS:
        tp = sum(c[v][d][0] for v in vids); p = sum(c[v][d][1] for v in vids); r = sum(c[v][d][2] for v in vids)
        res[d] = 2 * tp / (p + r) if p + r else 0.0
    return res


def regime(f, ds):
    return float(np.mean([f[d] for d in ds]))


def summarize(methods, rand, upper, vids):
    """방법별 굵기별 F1, 듬성·자세히 평균, 위치 비율 (방법-무작위)/(위쪽-무작위), 클립 부트스트랩 95% 구간."""
    def stats(sample):
        L, U = f1(rand, sample), f1(upper, sample)
        out = {}
        for name, c in methods.items():
            M = f1(c, sample)
            row = {f"d{d}": M[d] for d in DENS}
            for tag, ds in (("sparse", SPARSE), ("d4", (4,)), ("dense", DENSE), ("all", DENS)):
                m, lo, up = regime(M, ds), regime(L, ds), regime(U, ds)
                row[tag] = m
                row[f"ratio_{tag}"] = (m - lo) / (up - lo) if up - lo > 1e-9 else float("nan")
            out[name] = row
        for tag, ds in (("sparse", SPARSE), ("d4", (4,)), ("dense", DENSE), ("all", DENS)):
            out.setdefault("_random", {})[tag] = regime(L, ds)
            out.setdefault("_upper", {})[tag] = regime(U, ds)
        for d in DENS:
            out["_random"][f"d{d}"] = L[d]; out["_upper"][f"d{d}"] = U[d]
        return out

    point = stats(vids)
    rng = random.Random(SEED)
    boots = [stats([rng.choice(vids) for _ in vids]) for _ in range(N_BOOT)]
    res = {}
    for name, row in point.items():
        res[name] = {}
        for key, val in row.items():
            arr = np.array([b[name][key] for b in boots], float)
            arr = arr[np.isfinite(arr)]
            ci = [round(float(x), 4) for x in np.percentile(arr, [2.5, 97.5])] if len(arr) else [None, None]
            res[name][key] = dict(v=round(float(val), 4), ci=ci)
    return res


# ---------- 단계 ----------

def reference(vids, out_dir):
    """기준 경계를 저장한다(c0 등 다른 세션이 같은 기준으로 채점하도록)."""
    refs = {}
    for v in vids:
        n = n_of(v)
        refs[v] = dict(n=n, by_d={d: peaks(ref_score(v, n), n)[d] for d in DENS})
    (out_dir / "reference_boundaries.json").write_text(json.dumps(dict(
        definition="preregistration.md 2절 주 기준: Luna 120장 448px 지시문 v4f 1초 판독 라벨만으로 만든 강도의 봉우리(2초 억제, 끝 1초 제외)",
        k_rule="k = max(1, round(분당 개수 × n / 60)), n = 370 120장 판독 라벨 초 수", clips=refs), ensure_ascii=False), encoding="utf-8")
    return refs


def has(kind, v):
    try:
        _full_rows(v, kind)
        return True
    except FileNotFoundError:
        return False


UPPERS = ("rr", "b72", "g4")  # 2판: rr(같은 설정 다시 읽기)이 주 값, 72장 지시문 판 4e·4×4 격자는 보조


FROZEN = None  # 정정(2026-11-02): --frozen-ref면 runs/ref/reference_boundaries.json의 기준 경계를 그대로 쓴다


def ref_peaks(v, n):
    """기준 경계. CLIP 글 인코더를 GPU 묶음으로 돌리면 실행마다 봉우리가 아주 조금 달라진다(시험 20클립 6,338개 중 15개).
    그래서 고정 파일이 있으면 그것을 쓴다. 다른 세션(c0)도 같은 파일로 채점한다."""
    if FROZEN is not None and v in FROZEN:
        return {d: FROZEN[v]["by_d"][str(d)] for d in DENS}
    return peaks(ref_score(v, n), n)


def gather(vids, with_s1):
    """클립별 기준·방법 경계 개수 표. 반환 rows[기준][이름][클립] = {d: (tp, 예측 수, 기준 수)}."""
    rows = {"ref": {}, "ref376": {}}
    for i, v in enumerate(vids):
        n = n_of(v)
        r = ref_peaks(v, n)
        rows["ref"].setdefault("_random", {})[v] = random_counts(v, n, r)
        upper = {k: luna_part(v, n, k) for k in UPPERS if has(k, v)}
        for k, s in upper.items():
            rows["ref"].setdefault(f"upper_{k}", {})[v] = counts(peaks(s, n), r)
        if with_s1:
            s1 = sc.zn(s1_cos(v, n, 3))
            r376 = peaks(s1 + luna_part(v, n, "b120f"), n)
            rows["ref376"].setdefault("_random", {})[v] = random_counts(v, n, r376)
            for k, s in upper.items():  # 376 방식 위쪽 기준: 다른 판독 라벨 + 같은 S1(376 real-b72a와 같은 계산)
                rows["ref376"].setdefault(f"upper_{k}", {})[v] = counts(peaks(s1 + s, n), r376)
            cands = {}
            for w in (1, 2, 3, 4, 6):
                cands[f"s1cos_w{w}"] = peaks(sc.zn(s1_cos(v, n, w)), n)
            feats = fit_feats(lab.emb(B16, v), n)
            for ml in (2, 3, 4):
                cands[f"clipkts_m{ml}"] = kts271_peaks(feats, n, ml)
            for s1w in (0, 0.5, 1, 2):
                for fill in ("near", "s1"):
                    if has("e3", v):
                        cands[f"luna3s_s{s1w}_{fill}"] = peaks(three_sec(v, n, s1w, fill, True), n)
                    cands[f"luna3sim_s{s1w}_{fill}"] = peaks(three_sec(v, n, s1w, fill, False), n)
            cands["luna1s_lfuse"] = peaks(s1 + luna_part(v, n, "b120f"), n)
            for name, p in cands.items():
                rows["ref"].setdefault(name, {})[v] = counts(p, r)
                rows["ref376"].setdefault(name, {})[v] = counts(p, r376)
        print(f"{i + 1}/{len(vids)} {v} n={n}", flush=True)
    return rows


def fit_feats(e, n):
    e = np.asarray(e, np.float64)
    return e[:n] if len(e) >= n else np.vstack([e, np.repeat(e[-1:], n - len(e), 0)])


def score_table(r, vids):
    """위쪽 기준 주 값은 rr(모든 클립에 있을 때), 아니면 b72. 모든 클립에 있는 방법만 채점한다."""
    primary = next(k for k in UPPERS if len(r.get(f"upper_{k}", {})) == len(vids))
    methods = {name: c for name, c in r.items() if not name.startswith("_") and len(c) == len(vids)}
    missing = sorted(name for name, c in r.items() if not name.startswith("_") and len(c) != len(vids))
    return dict(upper_primary=primary, missing_methods=missing,
                table=summarize(methods, r["_random"], r[f"upper_{primary}"], vids))


def run(stage, args):
    sp = split()
    out_dir = HERE / "runs" / (stage + ("_frozenref" if FROZEN is not None else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if stage == "ref":
        allv = sp["dev"] + sp["test"]
        reference(allv, out_dir)
        rows = gather(allv, False)
        res = {name: score_table({k: {v: c[v] for v in vv if v in c} for k, c in rows["ref"].items()}, vv)
               for name, vv in (("dev", sp["dev"]), ("test", sp["test"]))}
        vids = allv
    else:
        vids = sp["test"] if stage == "test" else sp["dev"]
        rows = gather(vids, True)
        res = {refname: score_table(rows[refname], vids) for refname in ("ref", "ref376")}
    meta = dict(stage=stage, frozen_ref=FROZEN is not None, clips=len(vids), seconds=round(time.time() - t0, 1), luna_calls_in_this_script=0, code_commit=git_head(),
                shared=str(args.shared))
    (out_dir / "results.json").write_text(json.dumps(dict(meta=meta, results=res), ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", out_dir / "results.json", meta)


def git_head():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    except OSError:
        return None


def committed(path):
    st = subprocess.run(["git", "status", "--porcelain", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    lg = subprocess.run(["git", "log", "-1", "--format=%H", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    return bool(lg) and not st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("ref", "dev", "test"))
    ap.add_argument("--shared", default=str(WS / "shared-data"))
    ap.add_argument("--frozen-ref", action="store_true", help="정정 실행: 고정한 기준 경계 파일을 쓴다(결과는 runs/<단계>_frozenref/)")
    a = ap.parse_args()
    setup(a.shared)
    global FROZEN
    if a.frozen_ref:
        FROZEN = json.loads((HERE / "runs" / "ref" / "reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    if a.stage == "test" and not committed(HERE / "choice.json"):
        sys.exit("choice.json이 커밋되지 않았습니다. 개발 결과로 설정을 고르고 커밋한 뒤 시험을 실행합니다.")
    run(a.stage, a)


if __name__ == "__main__":
    main()
