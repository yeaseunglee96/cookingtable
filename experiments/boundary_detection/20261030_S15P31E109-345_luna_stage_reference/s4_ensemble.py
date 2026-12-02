"""S15P31E109-345: 판독 2회를 초마다 합친 라벨이 단일 판독보다 쇼츠 구간을 더 일관되게 만드는가. 모델 호출 없음.

합치기(README 사전 등록): 초마다 키(s4_rules.keyseq)가 두 판독에서 같으면 그대로, 다르면 두 판독의 앞뒤 2초(총 10개)
다수결, 그래도 동점이면 첫 번째 판독 쪽. 그다음 s4_rules.segments로 묶는다.
비교: 앙상블 a+b vs c+d 와, 단일 판독 4회(a·b·c·d) 6쌍 평균. 지표는 경계 ±2초 F1(무작위 대비 향상)과 초 단위 키 일치율.
실행: python s4_ensemble.py --runs v4lb18-a v4lb18-b v4lb18-c v4lb18-d
"""
import argparse
import collections
import itertools
import json
import random

import numpy as np

from evaluate import HERE, SEED, summary
from s4_rules import keyseq, segments

SETTINGS = (("family", 5), ("family", 8), ("family", 12), ("object", 5), ("object", 8))


def merge(ka: list, kb: list) -> list:
    n = min(len(ka), len(kb))
    out = []
    for t in range(n):
        if ka[t] == kb[t]:
            out.append(ka[t])
            continue
        win = ka[max(0, t - 2):t + 3] + kb[max(0, t - 2):t + 3]
        c = collections.Counter(win).most_common()
        top = [k for k, m in c if m == c[0][1]]
        out.append(ka[t] if ka[t] in top else (kb[t] if kb[t] in top and len(top) == 1 else ka[t]))
    return out


def edges_of(keys: list, min_s: int) -> list[float]:
    return [float(s[0]) for s in segments(keys, min_s)[1:]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs=4, default=["v4lb18-a", "v4lb18-b", "v4lb18-c", "v4lb18-d"])
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    durations = [c["duration_s"] for c in clips]
    lab = {r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
               for c in clips] for r in a.runs}
    out = {}
    for key, min_s in SETTINGS:
        ks = {r: [keyseq(x, key) for x in lab[r]] for r in a.runs}
        single = []
        for ra, rb in itertools.combinations(a.runs, 2):
            res = summary([(edges_of(y, min_s), edges_of(x, min_s)) for x, y in zip(ks[ra], ks[rb])], durations,
                          random.Random(SEED))
            agree = np.mean([np.mean([p == q for p, q in zip(x, y)]) for x, y in zip(ks[ra], ks[rb])])
            single.append((res["tol_2"]["f1"], res["tol_2"]["gain_over_random"], agree))
        r1, r2, r3, r4 = a.runs
        ens1 = [merge(x, y) for x, y in zip(ks[r1], ks[r2])]
        ens2 = [merge(x, y) for x, y in zip(ks[r3], ks[r4])]
        res = summary([(edges_of(y, min_s), edges_of(x, min_s)) for x, y in zip(ens1, ens2)], durations, random.Random(SEED))
        agree = np.mean([np.mean([p == q for p, q in zip(x, y)]) for x, y in zip(ens1, ens2)])
        mean_len = sum(durations) / sum(len(edges_of(x, min_s)) + 1 for x in ens1)
        out[f"{key}|{min_s}"] = {"single_pairs": single, "ensemble": {"f1": res["tol_2"]["f1"], "gain": res["tol_2"]["gain_over_random"],
                                                                        "ci": res["tol_2_bootstrap_95ci"], "agree": agree},
                                 "ensemble_mean_len_s": mean_len}
        sf = [s[0] for s in single]
        print(f"{key:7s} min{min_s:3d}s  single F1 {np.mean(sf):.3f} (range {min(sf):.3f}-{max(sf):.3f}) agree {np.mean([s[2] for s in single]):.3f}"
              f"  | ensemble F1 {res['tol_2']['f1']:.3f} gain {res['tol_2']['gain_over_random']:+.3f} "
              f"ci {res['tol_2_bootstrap_95ci'][0]:.2f}-{res['tol_2_bootstrap_95ci'][1]:.2f} agree {agree:.3f}  mean {mean_len:.1f}s")
    (HERE / "runs" / "s4_ensemble.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
