"""S15P31E109-345: AI 정답(lean + 18장 판독 → 규칙 묶기)으로 S1을 학습해 큰 전환(쇼츠 구간 경계)을 예측한다.

정답: s4_rules(동사 묶음, 최소 3초)로 묶은 쇼츠 구간 경계. 모델 호출 없음(학습·추론은 CPU).
입력(1초마다, 4fps CLIP ViT-B/32 임베딩에서): 앞뒤 창 평균 코사인 거리(1·2·4·8초), 그 변화량, 주기성 점수,
  픽셀 차분(1초 창), 가장 가까운 KTS 변화점까지 거리(분당 6·15개), 앞뒤 1~2초의 같은 값(문맥).
모델: HistGradientBoostingClassifier. 목표는 "그 초 ±1초 안에 경계가 있다".
선택: 개발 10편에서 영상 하나씩 빼고 학습하는 교차 검증 예측으로 문턱·NMS 간격을 고르고, 개발 전체로 다시 학습한 뒤
  미관측 11편에 한 번만 적용한다.
평가: 경계 ±2초 F1, 같은 개수 무작위 F1, 천장(같은 방식 다른 판독 실행의 경계), 천장 정규화 = (F1 − 무작위)/(천장 − 무작위).
  비교 기준: 학습 없는 KTS(개발에서 고른 밀도).
실행(작업용 가상환경): python s1_learn.py
사후 변형(사전 등록 실행 결과를 본 뒤 추가, 미관측 11편은 이미 노출됨):
  --thr-min 0.05  문턱 탐색 하한(사전 등록 실행은 0.15에서 골라져 탐색 범위 끝에 걸림)
  --train-runs v4lb18-a v4lb18-b v4lb18-c v4lb18-d  개발 판독 여러 회를 각각 학습 정답으로 쌓는다(문턱 선택은 v4lb18-a 기준 그대로)
  --roi  작업 영역 입력 추가(s1_signals_roi.py): 잘라낸 영역 CLIP 앞뒤 거리(1·2·4·8초)와 변화량, 8×4칸 움직임 분포(초 평균)와
         앞뒤 2초 분포의 거리. 이때부터 S1 학습에 한 번도 쓰지 않은 미관측 4편(ho-a, 천장 ho-b)도 함께 평가한다.
"""
import argparse
import json
import pathlib
import random

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from s1_eval import kts  # 공용 평가기(tools/boundary_eval) 경로도 여기서 잡힌다
from boundary_eval import counts_metric, match_boundaries  # noqa: E402
from repetition_marks import periodicity
import s4_rules

HERE = pathlib.Path(__file__).resolve().parent
SEED = 20261030
DEV = ("selection.json", "v4lb18-a", "v4lb18-b", "cache_signals")
TEST = ("selection_heldout2.json", "ho2-a", "ho2-b", "cache_signals_ho2")
TEST4 = ("selection_heldout.json", "ho-a", "ho-b", "cache_signals_ho")
ROI_DIR = {"cache_signals": "cache_roi", "cache_signals_ho2": "cache_roi_ho2", "cache_signals_ho": "cache_roi_ho"}
MIN_S = 3


def gold_edges(run: str, key: str) -> tuple[list[float], int]:
    rows = json.loads((HERE / "runs" / run / key / "labels.json").read_text(encoding="utf-8"))
    return [float(s[0]) for s in s4_rules.segments(s4_rules.keyseq(rows, "family"), MIN_S)[1:]], len(rows)


def window_dist(e: np.ndarray, fps: int, n: int, w: int) -> np.ndarray:
    d = np.zeros(n)
    for t in range(n):
        c = t * fps
        a, b = e[max(0, c - w * fps):c], e[c:c + w * fps]
        if len(a) and len(b):
            ma, mb = a.mean(0), b.mean(0)
            d[t] = 1 - ma @ mb / (np.linalg.norm(ma) * np.linalg.norm(mb) + 1e-9)
    return d


ROI = False


def roi_features(npz: pathlib.Path, n: int) -> list:
    z = np.load(npz)
    e, grid, fps = z["roi_emb"], z["grid"], int(z["fps"])
    cols = []
    for w in (1, 2, 4, 8):
        d = window_dist(e, fps, n, w)
        cols += [d, np.r_[0, np.diff(d)]]
    g = np.array([grid[t * fps:(t + 1) * fps].mean(0) if t * fps < len(grid) else np.zeros(grid.shape[1]) for t in range(n)])
    gn = g / (g.sum(1, keepdims=True) + 1e-9)
    cols += list(gn.T)
    cols.append(g.mean(1))
    cols.append(window_dist(np.repeat(gn, fps, axis=0), fps, n, 2))
    return cols


def features(npz: pathlib.Path, n: int) -> np.ndarray:
    z = np.load(npz)
    e, pix, fps = z["emb"], z["pix"], int(z["fps"])
    e = e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9)
    cols = []
    for w in (1, 2, 4, 8):
        d = window_dist(e, fps, n, w)
        cols.append(d)
        cols.append(np.r_[0, np.diff(d)])
    cols.append(periodicity(npz, n))
    pw = np.array([pix[t * fps:(t + 1) * fps].mean() if t * fps < len(pix) else 0 for t in range(n)])
    cols.append(pw)
    e1 = e[::fps][:n]
    for dens in (6, 15):
        cps = np.array(kts(e1, max(1, round(dens * n / 60))) or [0])
        cols.append(np.array([min(5, np.min(np.abs(cps - t))) for t in range(n)], float))
    if ROI:
        cols += roi_features(npz.parent.parent / ROI_DIR[npz.parent.name] / npz.name, n)
    base = np.stack(cols, 1)
    ctx = [np.roll(base, s, axis=0) for s in (-2, -1, 1, 2)]
    return np.concatenate([base] + ctx, 1)


def targets(edges: list[float], n: int) -> np.ndarray:
    y = np.zeros(n, int)
    for b in edges:
        for t in range(int(b) - 1, int(b) + 2):
            if 0 <= t < n:
                y[t] = 1
    return y


def peaks(p: np.ndarray, thr: float, gap: int) -> list[float]:
    out = []
    for t in np.argsort(-p):
        if p[t] < thr:
            break
        if t > 0 and all(abs(t - q) >= gap for q in out):
            out.append(int(t))
    return sorted(float(t) for t in out)


def micro(preds, refs, tol=2.0) -> dict:
    tp = fp = fn = 0
    for p, r in zip(preds, refs):
        m = len(match_boundaries(p, r, tol))
        tp, fp, fn = tp + m, fp + len(p) - m, fn + len(r) - m
    return counts_metric(tp, fp, fn)


def random_f1(preds, refs, ns, reps=200) -> float:
    rng = random.Random(SEED)
    vals = []
    for _ in range(reps):
        fake = [sorted(rng.sample(range(1, max(2, n)), min(len(p), max(1, n - 1)))) if p else [] for p, n in zip(preds, ns)]
        vals.append(micro(fake, refs)["f1"])
    return float(np.mean(vals))


def load(split):
    sel, gold, peer, sig = split
    clips = json.loads((HERE / sel).read_text(encoding="utf-8"))
    data = []
    for c in clips:
        k = c["clip_sha256"][:12]
        ge, n = gold_edges(gold, k)
        pe, _ = gold_edges(peer, k)
        X = features(HERE / sig / f"{k}.npz", n)
        data.append({"key": k, "n": n, "X": X, "y": targets(ge, n), "gold": ge, "peer": pe})
    return data


def report(name, preds, data) -> dict:
    refs = [d["gold"] for d in data]
    ns = [d["n"] for d in data]
    m = micro(preds, refs)
    rnd = random_f1(preds, refs, ns)
    ceil = micro([d["peer"] for d in data], refs)["f1"]
    norm = (m["f1"] - rnd) / (ceil - rnd) if ceil > rnd else float("nan")
    per_min = sum(map(len, preds)) / (sum(ns) / 60)
    print(f"{name:28s} F1 {m['f1']:.3f} P {m['precision']:.3f} R {m['recall']:.3f} | random {rnd:.3f} | ceiling {ceil:.3f} | "
          f"normalized {norm:.3f} | pred/min {per_min:.1f}")
    return {**m, "random_f1": rnd, "ceiling_f1": ceil, "normalized": norm, "pred_per_min": per_min}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--thr-min", type=float, default=0.15)
    ap.add_argument("--train-runs", nargs="+", default=[DEV[1]])
    ap.add_argument("--out", default="s1_learn.json")
    ap.add_argument("--roi", action="store_true")
    a = ap.parse_args()
    global ROI
    ROI = a.roi
    dev, test = load(DEV), load(TEST)
    for d in dev:  # 학습용 정답(여러 판독 실행이면 같은 입력을 실행 수만큼 쌓는다)
        d["ys"] = [targets(gold_edges(r, d["key"])[0], d["n"]) for r in a.train_runs]
    stack = lambda xs: (np.concatenate([x["X"] for x in xs for _ in x["ys"]]), np.concatenate([y for x in xs for y in x["ys"]]))
    clf = lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
                                                 random_state=SEED)
    # 개발 교차 검증 예측
    oof = []
    for i, d in enumerate(dev):
        tr = [x for j, x in enumerate(dev) if j != i]
        m = clf().fit(*stack(tr))
        oof.append(m.predict_proba(d["X"])[:, 1])
    best = None
    for thr in np.arange(a.thr_min, 0.75, 0.05):
        for gap in (2, 3, 4, 5):
            f = micro([peaks(p, thr, gap) for p in oof], [d["gold"] for d in dev])["f1"]
            if best is None or f > best[0]:
                best = (f, float(thr), gap)
    _, thr, gap = best
    print(f"개발 교차 검증으로 고른 문턱 {thr:.2f}, NMS 간격 {gap}초")
    out = {"threshold": thr, "gap": gap, "thr_min": a.thr_min, "train_runs": a.train_runs}
    out["dev_oof"] = report("학습 S1 (개발, 교차 검증)", [peaks(p, thr, gap) for p in oof], dev)
    # KTS 밀도를 개발에서 고름
    bestk = None
    for dens in (2, 3, 4, 6, 8, 10):
        pr = []
        for d, c in zip(dev, json.loads((HERE / DEV[0]).read_text(encoding="utf-8"))):
            e = np.load(HERE / DEV[3] / f"{d['key']}.npz")
            e1 = e["emb"][::int(e["fps"])][:d["n"]]
            pr.append([float(x) for x in kts(e1, max(1, round(dens * d["n"] / 60)))])
        f = micro(pr, [d["gold"] for d in dev])["f1"]
        if bestk is None or f > bestk[0]:
            bestk = (f, dens, pr)
    out["kts_density"] = bestk[1]
    out["dev_kts"] = report(f"KTS 분당 {bestk[1]} (개발)", bestk[2], dev)
    # 개발 전체로 학습 → 미관측
    model = clf().fit(*stack(dev))
    preds = [peaks(model.predict_proba(d["X"])[:, 1], thr, gap) for d in test]
    out["test_learned"] = report("학습 S1 (미관측 11편)", preds, test)
    kp = []
    for d in test:
        e = np.load(HERE / TEST[3] / f"{d['key']}.npz")
        e1 = e["emb"][::int(e["fps"])][:d["n"]]
        kp.append([float(x) for x in kts(e1, max(1, round(bestk[1] * d["n"] / 60)))])
    out["test_kts"] = report(f"KTS 분당 {bestk[1]} (미관측 11편)", kp, test)
    if ROI:
        t4 = load(TEST4)
        out["test4_learned"] = report("학습 S1 (미관측 4편)", [peaks(model.predict_proba(d["X"])[:, 1], thr, gap) for d in t4], t4)
        kp4 = []
        for d in t4:
            e = np.load(HERE / TEST4[3] / f"{d['key']}.npz")
            kp4.append([float(x) for x in kts(e["emb"][::int(e["fps"])][:d["n"]], max(1, round(bestk[1] * d["n"] / 60)))])
        out["test4_kts"] = report(f"KTS 분당 {bestk[1]} (미관측 4편)", kp4, t4)
    (HERE / "runs" / a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
