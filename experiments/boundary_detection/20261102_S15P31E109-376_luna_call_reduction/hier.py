"""S15P31E109-376 계층 실험(377 논문 1순위 TW-FINCH 아이디어): 굵게 자를 때 짧은 조각이 섞이는 문제.
지금 방식(TOP): 강도 상위 k개 봉우리. 봉우리가 2~3초 간격으로 붙어 있으면 굵은 굵기에서도 짧은 조각이 남는다.
비교 방식(모두 새 호출 없음, 1초 Luna 라벨 b120f 사용):
- AGG: 세밀한 경계(분당 12개 봉우리)에서 시작해, 이웃 구간 중 내용이 가장 비슷한 쌍부터 합친다.
       내용 = 구간 평균 CLIP 영상 임베딩 + 구간 평균 라벨 글 임베딩. 합칠 비용 = 내용 거리 × (짧은 구간이면 작게).
       어떤 굵기든 세밀한 경계의 부분집합이 되므로 굵기 사이 구간이 겹친다.
- TWF: TW-FINCH(시간 가중 1-최근접 이웃 연결 요소를 반복) 계층에서 경계 수가 목표에 가장 가까운 단계.
측정: EK100 개발·잠금이 아닌 개발 사람 주석 F1(행위·대상 층, 분당 d), 짧은 조각 비율(구간 < 5초), AI100은 조각 비율만.
실행: python hier.py ek_dev|ai100_dev
"""
import json
import sys

import numpy as np

import sim
from ek_eval import match_boundaries

lab, ri, ev, zs = sim.lab, sim.ri, sim.ev, None
DENS = (1, 2, 3, 4, 6, 8, 12)
FINE = 12


def content(v, n):
    import zeroshot
    e = lab.emb(ri.B16, v)[:n]
    rows = ev.dense(sim._full_rows(v, "b120f"), n)
    txt = [f"{r.get('verb') or ''} {r.get('object') or ''}".strip() or "nothing" for r in rows]
    t = zeroshot.text_embed(txt)[:n]
    return e, t


def seg_feat(e, t, a, b):
    x = e[a:b].mean(0); y = t[a:b].mean(0)
    return x / (np.linalg.norm(x) + 1e-9), y / (np.linalg.norm(y) + 1e-9)


def agg_order(s, e, t, n, tau):
    """세밀한 경계에서 합치는 순서. 반환: 합쳐 없앨 경계 순서(먼저 없앨 것부터)."""
    fine = lab.pick(s, max(1, round(FINE * n / 60)), dur=n)
    cuts = [int(c + 0.5) for c in fine]
    edges = [0] + cuts + [n]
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


def twfinch_levels(x):
    """TW-FINCH: 특징 x[n,D]. 반환: 단계별 초 라벨 목록(세밀 → 굵게)."""
    n = len(x)
    lab_ = np.arange(n)
    feats, times, members = x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9), np.arange(n, dtype=float), [[i] for i in range(n)]
    levels = []
    while len(feats) > 1:
        d = (1 - feats @ feats.T) * (np.abs(times[:, None] - times[None, :]) / n)
        np.fill_diagonal(d, np.inf)
        nn = d.argmin(1)
        parent = list(range(len(feats)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]; i = parent[i]
            return i
        for i, j in enumerate(nn):
            parent[find(i)] = find(int(j))
        roots = sorted({find(i) for i in range(len(feats))})
        if len(roots) == len(feats):
            break
        rid = {r: k for k, r in enumerate(roots)}
        new_members = [[] for _ in roots]
        for i in range(len(feats)):
            new_members[rid[find(i)]] += members[i]
        members = new_members
        lab_ = np.empty(n, int)
        for k, m in enumerate(members):
            lab_[m] = k
        feats = np.stack([x[m].mean(0) for m in members]); feats /= np.linalg.norm(feats, axis=1, keepdims=True) + 1e-9
        times = np.array([np.mean(m) for m in members])
        levels.append(lab_.copy())
    return levels


def label_bounds(lbl, n):
    return [i - 0.5 for i in range(1, n) if lbl[i] != lbl[i - 1] and 1.0 < i - 0.5 < n - 1.0]


def frag(bounds, n, short=5):
    e = [0] + [b + 0.5 for b in bounds] + [n]
    lens = np.diff(e)
    return float((lens < short).mean()) if len(lens) else 0.0


def main():
    split = sys.argv[1]
    data = sim.clips(split)
    methods = ["TOP", "AGG_t0", "AGG_t5", "AGG_t10", "AGG_t20", "TWF_img", "TWF_img_txt"]
    acc = {m: {d: [0, 0, 0, 0, 0, []] for d in DENS} for m in methods}  # tp_a, tp_o, k, n_a, n_o, frag
    for v, x in data.items():
        s = ri.lfuse(v, ("b120f",)); n = len(s)
        e, t = content(v, n)
        orders = {f"AGG_t{tau}": agg_order(s, e, t, n, tau) for tau in (0, 5, 10, 20)}
        tw = {"TWF_img": twfinch_levels(e), "TWF_img_txt": twfinch_levels(np.concatenate([e, t], 1))}
        for d in DENS:
            k = max(1, round(d * n / 60))
            for m in methods:
                if m == "TOP":
                    p = lab.pick(s, k, dur=n)
                elif m.startswith("AGG"):
                    p = agg_picks(*orders[m], k)
                else:
                    cands = [label_bounds(l, n) for l in tw[m]] or [[]]
                    p = min(cands, key=lambda b: abs(len(b) - k))
                a = acc[m][d]
                if x is not None:
                    a[0] += len(match_boundaries(p, x["refs"]["action"], 2.0)); a[1] += len(match_boundaries(p, x["refs"]["object"], 2.0))
                    a[3] += len(x["refs"]["action"]); a[4] += len(x["refs"]["object"])
                a[2] += len(p); a[5].append(frag(p, n))
    out = {}
    for m in methods:
        out[m] = {}
        for d in DENS:
            a = acc[m][d]
            row = {"per_min_k": a[2], "frag_lt5s": round(float(np.mean(a[5])), 3)}
            if a[3]:
                row["F_action"] = round(2 * a[0] / (a[2] + a[3]), 4); row["F_object"] = round(2 * a[1] / (a[2] + a[4]), 4)
            out[m][d] = row
        print(m, json.dumps({d: out[m][d] for d in (1, 2, 4, 12)}, ensure_ascii=False), flush=True)
    (sim.HERE / "runs" / f"hier_{split}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
