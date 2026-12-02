"""S15P31E109-345: S1이 고른 초만 S3가 읽으면 타임라인을 얼마나 복원하는가 — 오라클 판독 모의실험. 모델 호출 없음.

S3가 고른 초의 라벨을 정답 그대로 읽는다고 가정하고(오라클), 읽지 않은 초는 직전에 읽은 라벨을 이어 쓴다.
같은 판독 예산(분당 읽는 프레임 수)에서 프레임을 고르는 방법을 비교한다.
- uniform: 균등 간격
- s1:<방법>: S1 후보 시점마다 [c-1, c, c+1] 세 장(후보 수 = 예산/3)
- s1c:<방법>: S1 후보 시점 c와 c+1 두 장 + 남는 예산은 균등(후보 수 = 예산/3, 나머지 1/3 균등)
지표(정답 = --ref 실행): 초 단위 동사·동사 묶음 일치율, 동사 묶음 지속 전환 경계 ±2초 F1.
천장 비교: 같은 설정 Luna 두 실행(--ref vs --peer)의 같은 지표.
실행: python s3_sim.py --ref v4-a --peer v4-b → runs/s3_sim_<ref>.json
"""
import argparse
import json

import numpy as np

from evaluate import HERE
from evaluate_v4 import keys, kinded_boundaries
from boundary_eval import counts_metric, match_boundaries  # noqa: E402
from s1_eval import kts, nms_pick, scores

BUDGETS = (6, 9, 12, 18, 24, 30)  # 분당 읽는 프레임 수 (1fps 전체 = 60)


def reconstruct(seq: list, read: set) -> list:
    out, last = [], None
    first = min(read) if read else 0
    for t in range(len(seq)):
        if t in read:
            last = seq[t]
        out.append(last if last is not None else seq[first])
    return out


def reconstruct_nearest(seq: list, read: set) -> list:
    """읽지 않은 초는 가장 가까운 읽은 초의 라벨로 채운다(같으면 앞쪽)."""
    rs = np.array(sorted(read))
    idx = np.clip(np.searchsorted(rs, np.arange(len(seq))), 1, len(rs) - 1) if len(rs) > 1 else None
    out = []
    for t in range(len(seq)):
        if idx is None:
            out.append(seq[rs[0]])
            continue
        a, b = rs[idx[t] - 1], rs[idx[t]]
        out.append(seq[a] if abs(t - a) <= abs(b - t) else seq[b])
    return out


def reconstruct_segments(seq: list, cuts: list) -> tuple[list, set]:
    """S1 경계로 나눈 구간마다 가운데 초 하나를 읽고 그 라벨로 구간 전체를 채운다."""
    edges = [0] + sorted({int(round(c)) for c in cuts if 0 < round(c) < len(seq)}) + [len(seq)]
    out, read = [], set()
    for s, e in zip(edges, edges[1:]):
        m = (s + e - 1) // 2
        read.add(m)
        out += [seq[m]] * (e - s)
    return out, read


def metrics(pred_rows_keys: dict, gold_keys: dict) -> dict:
    res = {}
    for lv in ("verb", "family"):
        p, g = sum(pred_rows_keys[lv], []), sum(gold_keys[lv], [])
        res[f"agree_{lv}"] = float(np.mean([a == b for a, b in zip(p, g)]))
    tp = fp = fn = 0
    for p, g in zip(pred_rows_keys["family"], gold_keys["family"]):
        pb, gb = kinded_boundaries(p)["sustained"], kinded_boundaries(g)["sustained"]
        m = len(match_boundaries(pb, gb, 2.0))
        tp, fp, fn = tp + m, fp + len(pb) - m, fn + len(gb) - m
    res["family_sustained_f1_2s"] = counts_metric(tp, fp, fn)["f1"]
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="v4-a")
    ap.add_argument("--peer", default="v4-b")
    ap.add_argument("--signals", default="cache_signals", help="s1_signals.py 결과 폴더(임베딩 비교용)")
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    load = lambda r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                      for c in clips]
    gold, peer = load(a.ref), load(a.peer)
    gk = {lv: [keys(x, lv) for x in gold] for lv in ("verb", "family")}
    pk = {lv: [keys(x, lv)[:len(g)] for x, g in zip(peer, gk[lv])] for lv in ("verb", "family")}
    out = {"ceiling_peer": metrics(pk, gk), "rows": []}
    sig = [scores(np.load(HERE / a.signals / f"{c['clip_sha256'][:12]}.npz")) for c in clips]
    n = [len(g) for g in gk["verb"]]
    for budget in BUDGETS:
        plans = {}
        plans["uniform"] = [set(np.linspace(0, m - 1, max(1, round(budget * m / 60))).round().astype(int)) for m in n]
        for meth in ("emb1", "embw", "pixw", "kts"):
            ks = [max(1, round(budget / 3 * m / 60)) for m in n]
            if meth == "kts":
                cands = [[float(s["_e1"][0][i]) for i in kts(s["_e1"][1], k)] for s, k in zip(sig, ks)]
            else:
                cands = [nms_pick(*s[meth], k, gap=2.0) for s, k in zip(sig, ks)]
            plans[f"s1:{meth}"] = [{int(round(c)) + d for c in cs for d in (-1, 0, 1) if 0 <= int(round(c)) + d < m}
                                   for cs, m in zip(cands, n)]
            plans[f"s1c:{meth}"] = [{int(round(c)) + d for c in cs for d in (0, 1) if 0 <= int(round(c)) + d < m} |
                                    set(np.linspace(0, m - 1, max(1, len(cs))).round().astype(int))
                                    for cs, m in zip(cands, n)]
        # 사후 추가(첫 모의 결과를 본 뒤): 후보 주변을 읽는 대신 S1 구간마다 가운데 한 장을 읽어 구간 전체를 채운다.
        # 공정한 비교를 위해 균등 간격도 "가장 가까운 읽은 초로 채우기"로 함께 낸다.
        seg_plans = {}
        for meth in ("emb1", "embw", "pixw", "kts"):
            ks = [max(1, round(budget * m / 60)) - 1 for m in n]  # 구간 수 = 예산 → 경계 수 = 예산 - 1
            if meth == "kts":
                cuts = [[float(s["_e1"][0][i]) for i in kts(s["_e1"][1], k)] for s, k in zip(sig, ks)]
            else:
                cuts = [nms_pick(*s[meth], k, gap=1.0) for s, k in zip(sig, ks)]
            seg_plans[f"seg:{meth}"] = cuts
        evaluated = {name: ({lv: [reconstruct(g, r) for g, r in zip(gk[lv], reads)] for lv in ("verb", "family")}, reads)
                     for name, reads in plans.items()}
        evaluated["uniform_nn"] = ({lv: [reconstruct_nearest(g, r) for g, r in zip(gk[lv], plans["uniform"])]
                                    for lv in ("verb", "family")}, plans["uniform"])
        for name, cuts in seg_plans.items():
            per = {lv: [reconstruct_segments(g, c) for g, c in zip(gk[lv], cuts)] for lv in ("verb", "family")}
            evaluated[name] = ({lv: [x[0] for x in per[lv]] for lv in per}, [x[1] for x in per["verb"]])
        for name, (rk, reads) in evaluated.items():
            frames_per_min = sum(len(r) for r in reads) / (sum(n) / 60)
            row = {"budget": budget, "plan": name, "frames_per_min": round(frames_per_min, 2), **metrics(rk, gk)}
            out["rows"].append(row)
            print(f"{budget:3d} {name:10s} fpm {frames_per_min:5.1f} verb {row['agree_verb']:.3f} fam {row['agree_family']:.3f} "
                  f"susF1 {row['family_sustained_f1_2s']:.3f}", flush=True)
    print("ceiling(peer):", json.dumps(out["ceiling_peer"]))
    (HERE / "runs" / f"s3_sim_{a.ref}{'' if a.signals == 'cache_signals' else '_' + a.signals}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
