"""S15P31E109-369: 회사 정답 경계를 '들어가는 행의 라벨 종류'별로 나눠 재현율(±2초)을 본다. 어떤 전환을 놓치는지. 모델 호출 없음.
실행: python error_by_label.py --run rt_g3x3c320b36 [--level action --min 1]
"""
import argparse
import collections
import json
import pathlib
import re

from ek_eval import match_boundaries, pred_from_keys
from evaluate_runs import dense, keys, merge_short
from robotable_gt import boundaries

HERE = pathlib.Path(__file__).resolve().parent


def kind(label: str) -> str:
    s = re.sub(r"\(.*?\)|\s", "", label)
    return s[:6] or "(빈칸)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--level", default="action")
    ap.add_argument("--min", type=int, default=1)
    ap.add_argument("--tol", type=float, default=2.0)
    a = ap.parse_args()
    sel = json.loads((HERE / "selection_robotable.json").read_text(encoding="utf-8"))
    hit, tot = collections.Counter(), collections.Counter()
    for v in sel["videos"]:
        m = sel["meta"][v]
        ref, rows = boundaries(m["sheet"], m["duration_s"])
        lab = {t: l for t, l in rows}
        p = HERE / "runs" / a.run / v / "labels.json"
        if not p.exists():
            continue
        r = dense(json.loads(p.read_text(encoding="utf-8")), int(m["duration_s"]))
        pred = pred_from_keys(merge_short(keys(r, a.level), a.min), m["duration_s"])
        matched = {rr for _, rr in match_boundaries(pred, ref, a.tol)}
        for t in ref:
            k = kind(lab.get(t, ""))
            tot[k] += 1
            hit[k] += t in matched
    for k, n in tot.most_common():
        print(f"{k:10s} {n:4d}  재현율 {hit[k] / n:.2f}")


if __name__ == "__main__":
    main()
