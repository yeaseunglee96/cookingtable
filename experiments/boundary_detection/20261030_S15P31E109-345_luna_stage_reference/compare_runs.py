"""S15P31E109-345: 초 단위 행위 라벨을 내는 어떤 실행이든 v4 정답 여러 개와 같은 지표로 비교한다. 모델 호출 없음.

지표(s3_sim.metrics): 초 단위 동사·동사 묶음 일치율, 동사 묶음 지속 전환 ±2초 F1. 정답(--golds) 각각과 낸 값의 평균.
기준선: 전체 판독 Luna끼리(정답끼리 모든 방향)의 같은 지표 평균. 비용: 실행 summary.json의 입력 토큰 합.
실행: python compare_runs.py --runs v4p-a v4p-b [--golds v4-a v4-c v4-d]
"""
import argparse
import itertools
import json

import numpy as np

from evaluate import HERE
from evaluate_v4 import keys
from s3_sim import metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--golds", nargs="+", default=["v4-a", "v4-c", "v4-d"])
    a = ap.parse_args()
    clips = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
    load = lambda r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                      for c in clips]
    kk = lambda r: {lv: [keys(x, lv) for x in load(r)] for lv in ("verb", "family")}
    gk = {g: kk(g) for g in a.golds}
    trim = lambda k, ref: {lv: [x[:len(y)] for x, y in zip(k[lv], ref[lv])] for lv in k}
    tokens = lambda r: sum(s.get("input_tokens", 0) for s in json.loads((HERE / "runs" / r / "summary.json").read_text(encoding="utf-8")))
    mean = lambda ds, k: float(np.mean([d[k] for d in ds]))
    out = {"golds": a.golds, "rows": {}}
    peers = [metrics(trim(gk[b], gk[g]), gk[g]) for g, b in itertools.permutations(a.golds, 2)]
    out["rows"]["full_read_peers"] = {k: mean(peers, k) for k in peers[0]} | {"input_tokens": float(np.mean([tokens(g) for g in a.golds]))}
    for r in a.runs:
        pk = kk(r)
        ds = [metrics(trim(pk, gk[g]), gk[g]) for g in a.golds if g != r]
        out["rows"][r] = {k: mean(ds, k) for k in ds[0]} | {"input_tokens": tokens(r)}
    for name, v in out["rows"].items():
        print(f"{name:16s} verb {v['agree_verb']:.3f} fam {v['agree_family']:.3f} susF1 {v['family_sustained_f1_2s']:.3f} "
              f"input {v['input_tokens']:,.0f}")
    (HERE / "runs" / f"compare_{'_'.join(a.runs)}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
