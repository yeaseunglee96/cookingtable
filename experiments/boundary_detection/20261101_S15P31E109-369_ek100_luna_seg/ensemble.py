"""S15P31E109-369: 여러 판독 실행의 경계를 투표로 합친다(±1초 안에 k개 이상 실행이 경계를 냈으면 채택, 위치는 중앙값). 사후 시험, 모델 호출 없음.
실행: python ensemble.py --selection selection_robotable.json --runs rt_g4x4c240b128 rt_g4x4c240b128_r2 rt_g4x4c240b256 --level core
"""
import argparse, json, pathlib, statistics
from compare import load
from ek_eval import match_boundaries, pred_from_keys
from evaluate_runs import dense, keys, merge_short
HERE = pathlib.Path(__file__).resolve().parent

def vote(preds, k, win=1.0):
    pts = sorted((t, i) for i, p in enumerate(preds) for t in p); out = []; used = [False] * len(pts)
    for a, (t, i) in enumerate(pts):
        if used[a]: continue
        grp = [(b, pts[b]) for b in range(a, len(pts)) if not used[b] and pts[b][0] - t <= win]
        runs = {}
        for b, (tt, ii) in grp:
            runs.setdefault(ii, (b, tt))
        if len(runs) >= k:
            for b, _ in runs.values(): used[b] = True
            out.append(statistics.median(tt for _, tt in runs.values()))
        else:
            used[a] = True
    return sorted(out)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--selection", required=True); ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--level", default="core"); ap.add_argument("--min", type=int, default=1)
    a = ap.parse_args()
    sel = json.loads((HERE / a.selection).read_text(encoding="utf-8")); dur, ref = load(sel)
    vids = [v for v in sel["videos"] if all((HERE / "runs" / r / v / "summary.json").exists() for r in a.runs)]
    P = {v: [pred_from_keys(merge_short(keys(dense(json.loads((HERE / "runs" / r / v / "labels.json").read_text(encoding="utf-8")), int(dur[v])), a.level), a.min), dur[v]) for r in a.runs] for v in vids}
    for k in range(1, len(a.runs) + 1):
        res = []
        for t in (1.0, 2.0):
            tp = n = m = 0
            for v in vids:
                e = vote(P[v], k); tp += len(match_boundaries(e, ref[v], t)); n += len(e); m += len(ref[v])
            res.append(f"F1±{t:g} {2*tp/(n+m):.3f}")
        print(f"k={k}/{len(a.runs)}  분당 {n/sum(dur[v] for v in vids)*60:.1f}  " + "  ".join(res))

if __name__ == "__main__":
    main()
