"""S15P31E109-369: 두 조건의 ±2초 F1 차이를 영상 단위 짝지은 부트스트랩(2,000회)으로 잰다. 모델 호출 없음.
실행: python compare.py --selection selection_robotable.json --a rt_b18w640:action:1 --b rt_g4x4c240b128:core:1
조건 표기 = <실행>:<수준>:<min_s>. S1 실행은 <실행>:boundary:1.
"""
import argparse
import json
import pathlib
import random

from ek_eval import annotations, gt_boundaries, match_boundaries, pred_from_keys, video_info
from evaluate_runs import dense, keys, merge_short

HERE = pathlib.Path(__file__).resolve().parent


def load(sel):
    if "meta" in sel:
        from robotable_gt import boundaries
        dur = {v: sel["meta"][v]["duration_s"] for v in sel["videos"]}
        return dur, {v: boundaries(sel["meta"][v]["sheet"], dur[v])[0] for v in sel["videos"]}
    info, ann = video_info(), annotations(sel["videos"])
    dur = {v: info[v]["duration"] for v in sel["videos"]}
    return dur, {v: gt_boundaries(ann[v], dur[v])["action"] for v in sel["videos"]}


def counts(spec, videos, dur, ref, tol):
    run, level, m = spec.split(":")
    out = {}
    for v in videos:
        d = HERE / "runs" / run / v
        if level == "boundary":
            pred = [t for t in json.loads((d / "pred.json").read_text())["boundaries"] if 1 < t < dur[v] - 1]
        else:
            rows = dense(json.loads((d / "labels.json").read_text(encoding="utf-8")), int(dur[v]))
            pred = pred_from_keys(merge_short(keys(rows, level), int(m)), dur[v])
        tp = len(match_boundaries(pred, ref[v], tol))
        out[v] = (tp, len(pred) - tp, len(ref[v]) - tp)
    return out


def f1(c, vs):
    tp = sum(c[v][0] for v in vs); fp = sum(c[v][1] for v in vs); fn = sum(c[v][2] for v in vs)
    return 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selection", required=True)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--tol", type=float, default=2.0)
    a = ap.parse_args()
    sel = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    dur, ref = load(sel)
    videos = [v for v in sel["videos"] if all((HERE / "runs" / s.split(":")[0] / v / f).exists()
              for s, f in ((a.a, "summary.json" if ":boundary:" not in a.a else "pred.json"),
                           (a.b, "summary.json" if ":boundary:" not in a.b else "pred.json")))]
    ca, cb = counts(a.a, videos, dur, ref, a.tol), counts(a.b, videos, dur, ref, a.tol)
    rng = random.Random(20261101)
    deltas = sorted(f1(cb, s) - f1(ca, s) for s in ([rng.choice(videos) for _ in videos] for _ in range(2000)))
    res = {"a": a.a, "b": a.b, "videos": len(videos), "tol": a.tol, "f1_a": f1(ca, videos), "f1_b": f1(cb, videos),
           "delta": f1(cb, videos) - f1(ca, videos), "ci95": [deltas[49], deltas[1949]]}
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
