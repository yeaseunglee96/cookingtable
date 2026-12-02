"""움직임 S1 + Luna 3초마다 판독 결합의 이득. 정의는 preregistration.md.

  python combo.py dev    개발 101클립(움직임 S1은 5겹 겹 밖 예측) → runs/dev/results.json
  python combo.py test   choice.json이 커밋된 뒤에만, 시험 20클립 한 번 → runs/test/results.json
채점은 f5 bench.py(작업 트리가 f5 HEAD와 같아야 함)를 그대로 쓰고, 기준 경계는 고정 파일(bench.FROZEN)이다. 새 Luna 호출 없음.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import pathlib
import random
import subprocess
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
MOTION = HERE.parent / "20261102_ai100_motion_s1_reference"
sys.path.insert(0, str(MOTION))
import run as R  # noqa: E402  (움직임 S1 실험의 특징·학습·겹 나누기)

bench, pl = R.bench, R.pl
SEED = 20261102
FILLS = ("near", "mot")
WMS = (0.5, 1, 2, 4)
WCS = (0, 1)
DEFAULT = "L3near+m1+c0"


def f5_pin():
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=R.F5, capture_output=True, text=True).stdout.strip()
    out = {"f5_head": head}
    for rel in ("bench.py", "split.json", "runs/ref/reference_boundaries.json"):
        if subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=R.F5).returncode != 0:
            sys.exit(f"f5 {rel}이 f5 HEAD와 다릅니다(작업 트리 변경)")
        out[rel] = hashlib.sha256((R.F5 / rel).read_bytes()).hexdigest()
    return out


def motion_strengths(stage, vids, refs, sk):
    """{클립: 움직임 S1 강도}. 개발 = 5겹 겹 밖 예측(앞 실험과 같은 겹), 시험 = 앞 실험 저장 모델."""
    cache = HERE / "runs" / stage / "motion_strength.npz"
    if cache.exists():
        z = np.load(cache)
        return {v: z[v] for v in vids}
    out = {}
    if stage == "dev":
        for hold in R.folds(vids, sk):
            ms = R.train([v for v in vids if v not in hold], refs, True)
            for v in hold:
                out[v] = R.strength(*R.predict(ms, v, refs[v]["n"], True), "c+0.5f")
    else:
        import lightgbm as lgb
        ms = {k: lgb.Booster(model_file=str(MOTION / "runs/test/models" / f"gbm_emb_motion_{k}.txt")) for k in R.LAYERS}
        for v in vids:
            out[v] = R.strength(*R.predict(ms, v, refs[v]["n"], True), "c+0.5f")
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, **out)
    return out


def l3(v, n, fill, mot):
    """f5 three_sec의 라벨 부분: 실제 3초마다 판독으로 1초 라벨을 채우고 luna_part를 계산한다."""
    rows = bench._full_rows(v, "e3")
    if fill == "near":
        bench.SIM[v] = bench.ev.dense(rows, n)
    elif fill == "mot":
        bench.SIM[v] = bench.s1_fill(rows, n, mot)
    else:  # "cos": f5 방법 2와 같은 사진 변화 S1로 채우기
        bench.SIM[v] = bench.s1_fill(rows, n, bench.s1_cos(v, n, 3))
    return np.asarray(bench.luna_part(v, n, "sim3"), float)


def candidates(stage, choice=None):
    combos = [f"L3{f}+m{wm:g}+c{wc}" for f, wm, wc in itertools.product(FILLS, WMS, WCS)]
    if stage == "test":
        combos = [choice]
    return combos


def parse(name):
    f, m, c = name.split("+")
    return f[2:], float(m[1:]), float(c[1:])


def diff_ci(ca, cb, vids):
    rng = random.Random(SEED)
    out = {}
    for tag, ds in (("sparse", bench.SPARSE), ("dense", bench.DENSE), ("all", bench.DENS)):
        pt = bench.regime(bench.f1(ca, vids), ds) - bench.regime(bench.f1(cb, vids), ds)
        arr = []
        for _ in range(bench.N_BOOT):
            s = [rng.choice(vids) for _ in vids]
            arr.append(bench.regime(bench.f1(ca, s), ds) - bench.regime(bench.f1(cb, s), ds))
        out[tag] = dict(v=round(pt, 4), ci=[round(float(x), 4) for x in np.percentile(arr, [2.5, 97.5])])
    return out


def main(stage):
    pins = f5_pin()
    bench.setup(R.SHARED)
    frozen = json.loads((R.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    bench.FROZEN = frozen
    sp = bench.split()
    vids = sp["dev"] if stage == "dev" else sp["test"]
    missing = [v for v in vids if not bench.has("e3", v)]
    if missing:
        sys.exit(f"3초 판독이 없는 클립: {missing}")
    choice = json.loads((HERE / "choice.json").read_text(encoding="utf-8"))["chosen"] if stage == "test" else None
    t0 = time.time()
    mot = motion_strengths(stage, vids, frozen, R.source_keys())
    S = {"mot_only": {}, "f5_luna3s_s1_near": {}, "L3_near": {}}
    combos = candidates(stage, choice)
    for c in combos:
        S[c] = {}
    for i, v in enumerate(vids):
        n = frozen[v]["n"]
        m = R.fit_rows(mot[v][:, None], n)[:, 0]
        cos3 = bench.sc.zn(bench.s1_cos(v, n, 3))
        L = {f: l3(v, n, f, m) for f in FILLS}
        S["mot_only"][v] = bench.sc.zn(m)
        S["L3_near"][v] = L["near"]
        S["f5_luna3s_s1_near"][v] = L["near"] + 1.0 * cos3  # f5 three_sec(v, n, 1, "near", True)와 같은 식
        for c in combos:
            f, wm, wc = parse(c)
            S[c][v] = L[f] + wm * bench.sc.zn(m) + wc * cos3
        print(f"{i + 1}/{len(vids)} {v} n={n}", flush=True)
    C = {name: R.score(s, frozen, vids) for name, s in S.items()}
    rand = {v: bench.random_counts(v, frozen[v]["n"], {int(d): b for d, b in frozen[v]["by_d"].items()}) for v in vids}
    rows = bench.gather(vids, False)["ref"]
    if len(rows.get("upper_rr", {})) != len(vids):
        sys.exit("rr 위쪽 기준이 클립 전부에 없습니다")
    table = bench.summarize(C, rand, rows["upper_rr"], vids)
    pick = None
    if stage == "dev":
        dense = {c: table[c]["dense"]["v"] for c in combos}
        best = max(dense, key=dense.get)
        pick = DEFAULT if dense[best] - dense[DEFAULT] <= 0.005 else best
    target = pick if stage == "dev" else choice
    diffs = {f"{target} - mot_only": diff_ci(C[target], C["mot_only"], vids),
             f"{target} - f5_luna3s_s1_near": diff_ci(C[target], C["f5_luna3s_s1_near"], vids),
             "f5_luna3s_s1_near - mot_only": diff_ci(C["f5_luna3s_s1_near"], C["mot_only"], vids)}
    meta = dict(stage=stage, clips=len(vids), seconds=round(time.time() - t0, 1), luna_calls=0, upper="rr", frozen_ref=True, f5=pins,
                code_commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip(),
                default=DEFAULT, dev_pick=pick, test_choice=choice)
    out = HERE / "runs" / stage
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(dict(meta=meta, table=table, diffs=diffs), ensure_ascii=False, indent=1), encoding="utf-8")
    for name, row in table.items():
        if not name.startswith("_"):
            print(name, {k: row[k]["v"] for k in ("sparse", "ratio_sparse", "dense", "ratio_dense", "all")})
    print("pick", pick)
    print(json.dumps(diffs, ensure_ascii=False))


def committed(path):
    st = subprocess.run(["git", "status", "--porcelain", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    lg = subprocess.run(["git", "log", "-1", "--format=%H", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    return bool(lg) and not st


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "test" and not committed(HERE / "choice.json"):
        sys.exit("choice.json이 커밋되지 않았습니다.")
    main(stage)
