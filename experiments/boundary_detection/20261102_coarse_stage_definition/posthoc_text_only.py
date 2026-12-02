"""사후 분석(시험을 본 뒤, 사전 등록 밖): 이웃 구간 합치기에서 CLIP 영상 임베딩을 빼면 두 판독의 듬성 일치도가 얼마나 남나.

AGG_txt_t{tau}: 합칠 비용 = 라벨 글 임베딩 거리만(두 판독이 공유하는 영상 특징 없음)
AGG_img_t{tau}: 영상 임베딩 거리만(참고, 라벨은 세밀 경계 후보에만 들어감)
AGG_t20, CUR: 본 결과와 같은 계산(재현 확인용)
  python posthoc_text_only.py dev|test → runs/posthoc_text_only/<단계>.json
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

import stage as S

MODES = {"txt": (0.0, 1.0), "img": (1.0, 0.0), "both": (1.0, 1.0)}


def agg_order_w(s, e, t, n, tau, wi, wt):
    """stage.agg_order와 같고, 거리 = wi × 영상 거리 + wt × 글 거리."""
    fine = S.lab.pick(s, max(1, round(S.FINE * n / 60)), dur=n)
    edges = [0] + [int(c + 0.5) for c in fine] + [n]
    removed = []
    while len(edges) > 2:
        best, bi = None, None
        for i in range(1, len(edges) - 1):
            a, m, b = edges[i - 1], edges[i], edges[i + 1]
            fa, ga = S.seg_feat(e, t, a, m); fb, gb = S.seg_feat(e, t, m, b)
            dist = wi * (1 - fa @ fb) + wt * (1 - ga @ gb)
            short = min(m - a, b - m)
            cost = dist * (min(1.0, short / tau) if tau else 1.0)
            if best is None or cost < best:
                best, bi = cost, i
        removed.append(edges[bi] - 0.5)
        edges.pop(bi)
    return fine, removed


def defs(v, n, kind):
    s = S.strength(v, n, kind)
    K = {d: S.k_of(d, n) for d in S.DS}
    e, t = S.content(v, n, kind)
    D = {"CUR": {d: S.cur(v, n, kind, K[d]) for d in S.DS}}
    for mode, (wi, wt) in MODES.items():
        for tau in ((20,) if mode == "both" else S.TAUS):
            fine, removed = agg_order_w(s, e, t, n, tau, wi, wt)
            name = f"AGG_t{tau}" if mode == "both" else f"AGG_{mode}_t{tau}"
            D[name] = {d: S.agg_picks(fine, removed, K[d]) for d in S.DS}
    return D


def main(stage):
    vids = S.clips(stage)
    t0 = time.time()
    C, R = {}, {}
    for i, v in enumerate(vids):
        n = S.bench.n_of(v)
        Db, Dr = defs(v, n, "base"), defs(v, n, "rr")
        for name in Db:
            for d in S.DS:
                tag = f"d{d}"
                C.setdefault(name, {}).setdefault(tag, {})[v] = S.count(Dr[name][d], Db[name][d])
                R.setdefault(name, {}).setdefault(tag, {})[v] = (S.rand_tp(v, f"{name}|{d}", n, len(Dr[name][d]), Db[name][d]), len(Dr[name][d]), len(Db[name][d]))
        print(f"{i + 1}/{len(vids)} {v} n={n}", flush=True)
    table = S.summarize(C, R, vids, {k: None for k in C})
    out = S.HERE / "runs" / "posthoc_text_only"
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(stage=stage, clips=len(vids), posthoc=True, note="시험 결과(48a2f52820)를 본 뒤 34 요청으로 한 사후 분석. 사전 등록 판정에 쓰지 않음.",
                f5_head=S.f5_head(), seconds=round(time.time() - t0, 1))
    (out / f"{stage}.json").write_text(json.dumps(dict(meta=meta, table=table), ensure_ascii=False, indent=1), encoding="utf-8")
    for name, row in table.items():
        print(name, {k: (row[k]["v"], row[k]["ci"]) for k in ("sparse", "diff_cur_sparse", "kappa_sparse", "d4") if k in row})


if __name__ == "__main__":
    S.bench.setup(S.SHARED)
    main(sys.argv[1])
