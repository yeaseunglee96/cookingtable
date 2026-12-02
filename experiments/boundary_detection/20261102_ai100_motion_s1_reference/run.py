"""AI100 움직임 S1(375 판정 B)을 f5 벤치마크와 같은 기준·지표로 잰다. 정의는 preregistration.md.

  python run.py dev    개발 101클립, 출처 단위 5겹 겹 밖 예측 → runs/dev/results.json
  python run.py test   choice.json이 커밋된 뒤에만: 개발 전체로 학습 → 시험 20클립 → runs/test/results.json (+ 모델 파일)

채점·부트스트랩은 f5 bench.py(커밋 5b9e45de)의 함수를 그대로 불러 쓴다. 새 Luna 호출 없음.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import subprocess
import sys
import time

import numpy as np

import pipeline as pl

HERE = pathlib.Path(__file__).resolve().parent
WS = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace")
SHARED = WS / "shared-data"
F5 = WS / "S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark"
F5_COMMIT = "5b9e45de14"
sys.path.insert(0, str(F5))
import bench  # noqa: E402

SEED = 20261102
FOLDS = 5
LAYERS = {"coarse": "2", "fine": "8"}  # 학습 정답 = 기준 경계의 듬성(d=2)·자세한(d=8) 층
MIXES = {"c+0.5f": (1.0, 0.5), "f+0.5c": (0.5, 1.0)}  # (p_듬성 무게, p_자세히 무게), 첫째가 기본


def f5_files_pinned():
    """f5 파일이 기준 커밋과 같은지 확인한다(작업 트리에서 바뀌었으면 멈춘다)."""
    out = {}
    for rel in ("bench.py", "split.json", "runs/ref/reference_boundaries.json"):
        st = subprocess.run(["git", "diff", "--quiet", F5_COMMIT, "--", rel], cwd=F5).returncode
        if st != 0:
            sys.exit(f"f5 {rel}이 {F5_COMMIT}와 다릅니다")
        out[rel] = hashlib.sha256((F5 / rel).read_bytes()).hexdigest()
    return out


def source_keys():
    m = json.loads((WS / "S15P31E109/data/ai_training_100_20261021/manifest.json").read_text(encoding="utf-8"))
    return {"ai100-" + c["clip_sha256"][:12]: c["source_key"] for c in m["clips"]}


def fit_rows(X, n):
    return X[:n] if len(X) >= n else np.vstack([X, np.repeat(X[-1:], n - len(X), 0)])


_FEAT = {}


def feats(v, n, motion):
    key = (v, motion)
    if key not in _FEAT:
        e = np.load(SHARED / "ai100/emb/ViT-B-16_laion2b_s34b_b88k" / f"{v}.npy").astype(np.float64)
        mf = np.load(SHARED / "ai100/motion4" / f"{v}.npy") if motion else None
        _FEAT[key] = fit_rows(pl.channels(e, mf), n)
    return _FEAT[key]


def train(vids, refs, motion):
    import lightgbm as lgb
    X, Y = [], {k: [] for k in LAYERS}
    for v in vids:
        n = refs[v]["n"]
        X.append(feats(v, n, motion))
        y = pl.labels(n, {k: refs[v]["by_d"][d] for k, d in LAYERS.items()})
        for k in LAYERS:
            Y[k].append(y[k])
    X = np.concatenate(X)
    return {k: lgb.train(pl.PARAMS, lgb.Dataset(X, np.concatenate(Y[k])), 300) for k in LAYERS}


def predict(models, v, n, motion):
    X = feats(v, n, motion)
    return models["coarse"].predict(X), models["fine"].predict(X)


def strength(pc, pf, mix):
    a, b = MIXES[mix]
    s = a * pc + b * pf
    s[0] = 0
    return s


def folds(vids, sk):
    srcs = sorted({sk[v] for v in vids})
    random.Random(SEED).shuffle(srcs)
    return [{v for v in vids if sk[v] in set(srcs[f::FOLDS])} for f in range(FOLDS)]


def score(strengths, refs, vids):
    return {v: bench.counts(bench.peaks(strengths[v], refs[v]["n"]), {int(d): b for d, b in refs[v]["by_d"].items()}) for v in vids}


def baseline_tables(vids, refs):
    """무작위·위쪽 기준 개수(f5와 같은 함수). 위쪽 기준은 f5 gather 결과를 그대로 다시 계산한다."""
    rand = {v: bench.random_counts(v, refs[v]["n"], {int(d): b for d, b in refs[v]["by_d"].items()}) for v in vids}
    rows = bench.gather(vids, False)["ref"]
    primary = next(k for k in bench.UPPERS if len(rows.get(f"upper_{k}", {})) == len(vids))
    return rand, rows[f"upper_{primary}"], primary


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


def run(stage):
    pins = f5_files_pinned()
    bench.setup(SHARED)
    sp = bench.split()
    refs = json.loads((F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    sk = source_keys()
    t0 = time.time()
    vids = sp["dev"] if stage == "dev" else sp["test"]
    S = {"s1_cos_w3": {v: pl.zn(bench.s1_cos(v, refs[v]["n"], 3)) for v in vids}}
    P = {}
    if stage == "dev":
        for motion, name in ((False, "gbm_emb"), (True, "gbm_emb_motion")):
            P[name] = {}
            for hold in folds(vids, sk):
                ms = train([v for v in vids if v not in hold], refs, motion)
                for v in hold:
                    P[name][v] = predict(ms, v, refs[v]["n"], motion)
        mixes = list(MIXES)
    else:
        choice = json.loads((HERE / "choice.json").read_text(encoding="utf-8"))
        mixes = [choice["mix"]]
        for motion, name in ((False, "gbm_emb"), (True, "gbm_emb_motion")):
            ms = train(sp["dev"], refs, motion)
            mdir = HERE / "runs" / "test" / "models"
            mdir.mkdir(parents=True, exist_ok=True)
            for k, m in ms.items():
                m.save_model(str(mdir / f"{name}_{k}.txt"))
            P[name] = {v: predict(ms, v, refs[v]["n"], motion) for v in vids}
    for name, pp in P.items():
        for mix in mixes:
            S[f"{name}:{mix}"] = {v: strength(*pp[v], mix) for v in vids}
    C = {name: score(s, refs, vids) for name, s in S.items()}
    rand, upper, primary = baseline_tables(vids, refs)
    table = bench.summarize(C, rand, upper, vids)
    diffs = {}
    for mix in mixes:
        m = f"gbm_emb_motion:{mix}"
        diffs[f"{m} - s1_cos_w3"] = diff_ci(C[m], C["s1_cos_w3"], vids)
        diffs[f"{m} - gbm_emb:{mix}"] = diff_ci(C[m], C[f"gbm_emb:{mix}"], vids)
    meta = dict(stage=stage, clips=len(vids), seconds=round(time.time() - t0, 1), luna_calls=0, f5_commit=F5_COMMIT, f5_sha256=pins,
                code_commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip(),
                upper_primary=primary, folds=FOLDS if stage == "dev" else None, layers=LAYERS)
    out_dir = HERE / "runs" / stage
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(dict(meta=meta, table=table, diffs=diffs), ensure_ascii=False, indent=1), encoding="utf-8")
    for name, row in table.items():
        if not name.startswith("_"):
            print(name, {k: row[k]["v"] for k in ("sparse", "ratio_sparse", "dense", "ratio_dense", "all")})
    print(json.dumps(diffs, ensure_ascii=False))


def committed(path):
    st = subprocess.run(["git", "status", "--porcelain", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    lg = subprocess.run(["git", "log", "-1", "--format=%H", "--", str(path)], cwd=HERE, capture_output=True, text=True).stdout.strip()
    return bool(lg) and not st


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "test" and not committed(HERE / "choice.json"):
        sys.exit("choice.json이 커밋되지 않았습니다.")
    run(stage)
