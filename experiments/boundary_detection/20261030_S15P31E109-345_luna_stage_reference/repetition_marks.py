"""S15P31E109-345: 초 단위 행위 라벨에서 반복 구간을 계산으로 표시하고, 판독 반복 일관성과 S1 주기성 신호로 검증한다.
모델 호출 없음. 사람 기준을 쓰지 않는다.

표시(라벨만 보고 결정적으로 계산):
- 반복 동작(cyclic): 같은 동사가 RUN_MIN초 이상 이어지고 그 동사가 본래 반복하는 동작(CYCLIC). 예: 매초 cut.
- 지속 동작(sustained): 같은 동사가 RUN_MIN초 이상 이어지지만 반복 동작이 아님. 예: hold, arrange.
- 교대 반복(alt): 동사 두 개만 쓰이는 창에서, 각 토막이 ALT_PIECE초 이하이고 바뀜이 ALT_SWITCH번 이상, 전체 ALT_MIN초 이상.
  예: cut-cut-press_food-cut-press_food. 쉼(idle·none)·실패 초는 앞 동사를 이어 받아 끊지 않는다.
- 겹치면 교대 반복을 우선하고, 연속 동작과 교대가 붙어 있으면 하나로 합치지 않는다(종류가 다르므로).
검증:
- 일관성: 같은 영상의 판독 두 실행에서 초마다 "반복 중(run 또는 alt)"인지의 일치율과 Cohen κ, 종류별 κ.
- S1 주기성: 4fps CLIP 임베딩에서 시점 t 앞뒤 2초 창의 자기 유사도 S(k)(k=1..12프레임=0.25~3초)를 구해
  주기성 점수 = max_{k=2..12} S(k) − S(1). 반복 동작이면 몇 프레임 뒤 장면이 다시 비슷해져 점수가 커진다고 본다.
  "반복 중" 초와 아닌 초를 이 점수로 가르는 AUC를 낸다(0.5 = 무작위).
실행: python repetition_marks.py --runs v4lb18-a v4lb18-b v4lb18-c v4lb18-d
      python repetition_marks.py --runs ho2-a ho2-b --selection selection_heldout2.json --signals cache_signals_ho2
"""
import argparse
import itertools
import json
import pathlib

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
RUN_MIN, ALT_PIECE, ALT_SWITCH, ALT_MIN = 4, 3, 3, 6
REST = {"idle", "none", None}
# 사후 추가(개발 10편 결과를 본 뒤): 같은 동사 연속 구간이 전체 초의 약 63%라, 본래 반복하는 동작(칼질·젓기 등)과
# 그냥 이어지는 동작(들고 있기·정리 등)을 나눈다. 연속 구간의 동사가 모두 CYCLIC이면 "cyclic"(반복 동작), 아니면 "sustained".
CYCLIC = {"cut", "peel", "grate", "tear", "stir", "mix", "whisk", "knead", "mash", "press_food", "coat", "flip",
          "wipe", "wash_food", "wash_tool"}


def verbs_filled(rows: list) -> list:
    out, last = [], None
    for r in rows:
        v = r.get("verb")
        if v in REST or r.get("failed"):
            v = last
        out.append(v)
        last = v if v is not None else last
    first = next((v for v in out if v is not None), "none")
    return [v if v is not None else first for v in out]


def pieces(vs: list) -> list[list]:
    ps = []
    for t, v in enumerate(vs):
        if ps and ps[-1][2] == v:
            ps[-1][1] = t + 1
        else:
            ps.append([t, t + 1, v])
    return ps


def marks(rows: list) -> list[dict]:
    vs = verbs_filled(rows)
    ps = pieces(vs)
    n = len(vs)
    kind = [None] * n
    # 교대 반복: 연속된 토막들 중 동사 두 개만, 토막 길이 ALT_PIECE 이하인 가장 긴 줄
    i = 0
    while i < len(ps):
        j, used = i, set()
        while j < len(ps) and ps[j][1] - ps[j][0] <= ALT_PIECE and len(used | {ps[j][2]}) <= 2:
            used.add(ps[j][2])
            j += 1
        if j - i - 1 >= ALT_SWITCH and len(used) == 2 and ps[j - 1][1] - ps[i][0] >= ALT_MIN:
            for t in range(ps[i][0], ps[j - 1][1]):
                kind[t] = "alt"
            i = j
        else:
            i += 1
    for s, e, v in ps:
        if e - s >= RUN_MIN:
            for t in range(s, e):
                if kind[t] is None:
                    kind[t] = "run"
    segs = []
    for t, k in enumerate(kind):
        if k is None:
            continue
        if segs and segs[-1]["type"] == k and segs[-1]["end_s"] == t:
            segs[-1]["end_s"] = t + 1
        else:
            segs.append({"start_s": t, "end_s": t + 1, "type": k})
    for s in segs:
        s["verbs"] = sorted(set(vs[s["start_s"]:s["end_s"]]))
        if s["type"] == "run":
            s["type"] = "cyclic" if set(s["verbs"]) <= CYCLIC else "sustained"
    return segs


TYPES = ("cyclic", "alt", "sustained")


def per_second(segs: list, n: int) -> list:
    out = ["none"] * n
    for s in segs:
        for t in range(s["start_s"], min(s["end_s"], n)):
            out[t] = s["type"]
    return out


def kappa(a: list, b: list) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    cats = set(a) | set(b)
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def periodicity(npz: pathlib.Path, n_sec: int) -> np.ndarray:
    z = np.load(npz)
    e, fps = z["emb"], int(z["fps"])
    e = e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9)
    w = 2 * fps
    score = np.zeros(n_sec)
    for t in range(n_sec):
        c = t * fps + fps // 2
        lo, hi = max(0, c - w), min(len(e), c + w)
        S = []
        for k in range(1, 13):
            if hi - lo - k < 2:
                S.append(np.nan)
                continue
            S.append(float(np.mean(np.sum(e[lo:hi - k] * e[lo + k:hi], axis=1))))
        S = np.array(S)
        score[t] = np.nanmax(S[1:]) - S[0] if not np.isnan(S[0]) else 0.0
    return score


def auc(pos: np.ndarray, neg: np.ndarray) -> float:
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    allv = np.concatenate([pos, neg])
    ranks = allv.argsort().argsort() + 1
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--selection", default="selection.json")
    ap.add_argument("--signals", default="cache_signals")
    a = ap.parse_args()
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    out = {"params": {"RUN_MIN": RUN_MIN, "ALT_PIECE": ALT_PIECE, "ALT_SWITCH": ALT_SWITCH, "ALT_MIN": ALT_MIN},
           "runs": {}, "pairs": {}, "s1_periodicity": {}}
    secs = {}
    for r in a.runs:
        per = {}
        for c in clips:
            k = c["clip_sha256"][:12]
            rows = json.loads((HERE / "runs" / r / k / "labels.json").read_text(encoding="utf-8"))
            segs = marks(rows)
            per[k] = segs
            secs[(r, k)] = per_second(segs, len(rows))
            (HERE / "runs" / r / k / "repetition.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
        total = sum(len(secs[(r, c["clip_sha256"][:12])]) for c in clips)
        share = {t: sum(s.count(t) for (rr, _), s in secs.items() if rr == r) / total for t in TYPES}
        nseg = {t: sum(1 for k in per for s in per[k] if s["type"] == t) for t in TYPES}
        out["runs"][r] = {"share_seconds": share, "segments": nseg}
        print(f"{r}: 초 비율 " + " · ".join(f"{t} {share[t]:.2f}" for t in TYPES) + ", 구간 수 " + " · ".join(f"{t} {nseg[t]}" for t in TYPES))
    for ra, rb in itertools.combinations(a.runs, 2):
        A, B, A2, B2 = [], [], [], []
        for c in clips:
            k = c["clip_sha256"][:12]
            x, y = secs[(ra, k)], secs[(rb, k)]
            m = min(len(x), len(y))
            A += x[:m]
            B += y[:m]
        rep = lambda xs: ["rep" if v in ("cyclic", "alt") else "x" for v in xs]
        one = lambda xs, t: [t if v == t else "x" for v in xs]
        res = {"kappa_repetitive(cyclic+alt)": kappa(rep(A), rep(B)), "kappa_cyclic": kappa(one(A, "cyclic"), one(B, "cyclic")),
               "kappa_alt": kappa(one(A, "alt"), one(B, "alt")), "kappa_4way": kappa(A, B),
               "kappa_any_mark": kappa(["m" if v != "none" else "x" for v in A], ["m" if v != "none" else "x" for v in B])}
        out["pairs"][f"{ra}~{rb}"] = res
        print(f"{ra}~{rb}: " + " · ".join(f"{k} {v:.3f}" for k, v in res.items()))
    sigdir = HERE / a.signals
    if sigdir.exists():
        pos = {"cyclic": [], "alt": [], "sustained": []}
        neg = []
        r0 = a.runs[0]
        for c in clips:
            k = c["clip_sha256"][:12]
            f = sigdir / f"{k}.npz"
            if not f.exists():
                continue
            lab = secs[(r0, k)]
            sc = periodicity(f, len(lab))
            for t, v in enumerate(lab):
                (pos[v] if v in pos else neg).append(sc[t])
        neg = np.array(neg)
        for t in pos:
            out["s1_periodicity"][t] = {"auc_vs_none": auc(np.array(pos[t]), neg), "n": len(pos[t])}
        out["s1_periodicity"]["repetitive(cyclic+alt)"] = {"auc_vs_none": auc(np.array(pos["cyclic"] + pos["alt"]), neg)}
        out["s1_periodicity"]["cyclic_vs_sustained"] = {"auc": auc(np.array(pos["cyclic"]), np.array(pos["sustained"]))}
        print("S1 주기성 AUC(반복 중 vs 아님, 정답 " + r0 + "):", json.dumps(out["s1_periodicity"], ensure_ascii=False))
    name = "_".join(a.runs) if len(a.runs) <= 2 else f"{a.runs[0]}_x{len(a.runs)}"
    (HERE / "runs" / f"repetition_{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
