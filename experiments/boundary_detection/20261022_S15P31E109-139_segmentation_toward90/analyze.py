"""실행 결과의 오류 분해: 전환 유형·이웃 경계 간격별 재현율, 오탐이 찍힌 상태."""
import json
import sys
from collections import Counter

from common import match, sheet_videos, state_of

run, tol = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
res = json.load(open(f"runs/{run}/result.json", encoding="utf-8"))
vs = {v["video_id"]: v for v in sheet_videos()}
hit, tot, gh, gt_, fp = Counter(), Counter(), Counter(), Counter(), Counter()
for vid, r in res["per_video"].items():
    rows = vs[vid]["rows"]
    m = match(r["gt"], sorted(r[f"pred_tol{tol:g}"]), tol)
    found = {x["label_boundary_s"] for x in m["matches"]}
    used = {x["candidate_s"] for x in m["matches"]}
    starts = r["gt"]
    for i, (s, e, l) in enumerate(rows[1:], 1):
        if s <= 0:
            continue
        k = f"{state_of(rows[i - 1][2])}->{state_of(l)}"
        tot[k] += 1; hit[k] += round(s, 3) in found
        g = min([abs(s - x) for x in starts if x != round(s, 3)] + [99])
        b = "<=3s" if g <= 3 else ("3-6s" if g <= 6 else ">6s")
        gt_[b] += 1; gh[b] += round(s, 3) in found
    for p in r[f"pred_tol{tol:g}"]:
        if p not in used:
            cur = next((state_of(l) for s, e, l in rows if s <= p <= e + 1), "?")
            near = min([abs(p - x) for x in starts] + [99])
            fp[f"{cur}{' (GT<=6s)' if near <= 6 else ''}"] += 1
print(run, "tol", tol)
print(" recall by gap:", {b: f"{gh[b]}/{gt_[b]}={gh[b] / gt_[b]:.2f}" for b in sorted(gt_)})
print(" recall by transition:", ", ".join(f"{k} {hit[k]}/{v}" for k, v in tot.most_common(10)))
print(" false positives inside state:", dict(fp.most_common()))
