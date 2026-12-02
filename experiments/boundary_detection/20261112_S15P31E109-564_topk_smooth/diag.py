"""마디 1-아 보조 집계(판정에 쓰지 않음, 새 모델 호출 없음). 이미 받은 Opus 답과 포드 확률만 쓴다. 출력 diag.json."""
import json, math, statistics as st, sys
import topk as T
sys.stdout.reconfigure(encoding="utf-8")
Vd = T.V(); out = {}
for ds in ("locked", "ek11"):
    RK = T.ranked(ds); s1 = T.s1_state(ds, Vd); G = T.greedy(ds)
    # 고칠 수 있는 구간에서 "맞다" 이름의 확률과 1등 확률
    pf, p1, gap = [], [], []
    for k, s in s1.items():
        if s["fix"]:
            r = next(i for i, v in enumerate(s["v"]) if v == "yes")
            pf.append(RK[k][r][1]); p1.append(RK[k][0][1]); gap.append(RK[k][0][2] - RK[k][r][2])
    # 고칠 수 있는 구간 가운데 이웃 구간(앞 또는 뒤)의 1등 이름이 그 '맞다' 이름과 같은 구간 수(이어 붙이기가 닿을 수 있는 자리)
    nb = 0
    for (c, i), s in s1.items():
        if s["fix"]:
            r = next(j for j, v in enumerate(s["v"]) if v == "yes"); nm = s["top"][r]
            nb += any(RK.get((c, i + d), [("",)])[0][0] == nm for d in (-1, 1))
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None
    d = dict(fixable=len(pf), p_correct_median=q(pf, .5), p_correct_p90=q(pf, .9), p_top1_median=q(p1, .5),
             logprob_gap_median=q(gap, .5), logprob_gap_p10=q(gap, .1), fixable_with_neighbor_top1_same=nb)
    if ds == "ek11":
        grid = []
        for lam in T.LAMBDAS:
            A = T.smooth(ds, lam); gain = loss = other = 0
            for k in G:
                if A[k] != G[k]:
                    a = Vd.get(T.key(k[0], k[1], A[k])) == "yes"; g = Vd.get(T.key(k[0], k[1], G[k])) == "yes"
                    gain += a and not g; loss += g and not a; other += a == g
            grid.append(dict(lam=lam, changed=sum(A[k] != G[k] for k in G), wrong_to_right=gain, right_to_wrong=loss, same_verdict=other,
                             **T.erased_real_changes(ds, G, A, Vd)))
        d["lambda_grid"] = grid
    out[ds] = d
(T.ME / "diag.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
