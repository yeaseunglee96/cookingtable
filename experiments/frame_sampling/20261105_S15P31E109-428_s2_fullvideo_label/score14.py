"""S15P31E109-428 14절 채점(모델 호출 0). 10클립(eval_clips10.json)에서 조건별로 네 가지를 센다.
- stage: 단계 일치율(동작 묶음, lexicon v1.2) · short: 4초 미만 정답 구간 재현율(동작) — score_lex.py와 같은 판정
- time: 판독 라벨의 동작 묶음이 바뀌는 초를 정답 경계와 ±1초 일대일로 맞춘 F1
- seam: 묶음 첫 초에서 라벨이 바뀐 비율과, 그 바뀜 중 ±2초 안에 정답 경계가 없는 비율
클립 단위 짝지은 부트스트랩 2,000회(seed 20261105). 실행: python score14.py → runs/test/lex/s14.json
"""
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import coverage as C  # noqa: E402
import score as SC  # noqa: E402
import score_lex as X  # noqa: E402

SEED, B = 20261105, 2000


def match(gt, pr, tol=1):
    used, tp = set(), 0
    for g in gt:
        cand = [(abs(p - g), j) for j, p in enumerate(pr) if j not in used and abs(p - g) <= tol]
        if cand:
            used.add(min(cand)[1]); tp += 1
    return tp


def per_clip(c, cond):
    d = HERE / "runs" / "test" / c["key"] / f"480p_b64_{cond}"
    if cond == "U1r10":  # 10클립 재판독 = 앞서 읽은 U1r20(4클립) + 이번 U1rB(6클립)
        d = next((HERE / "runs" / "test" / c["key"] / f"480p_b64_{x}" for x in ("U1r20", "U1rB")
                  if (HERE / "runs" / "test" / c["key"] / f"480p_b64_{x}" / "segments.json").exists()), d)
    if not (d / "segments.json").exists():
        return None
    n = c["n"]
    lab = SC.filled(json.loads((d / "segments.json").read_text(encoding="utf-8")), n)[0]
    ref = X.ref_ps(c)
    js = [X.judge(a, b) for a, b in zip(ref, lab)]
    ev = [j for j in js if j]
    short = hit = 0
    for s, e, _ in c["segs_l"]:
        a, b = int(s), min(int(np.ceil(e)), n)
        sj = [js[t] for t in range(a, b) if js[t]]
        if e - s < 4 and sj:
            short += 1; hit += any(j["verb"] for j in sj)
    grp = [X.parse(x)[0] or x for x in lab]
    pr = [t for t in range(1, n) if grp[t] != grp[t - 1]]
    calls = sorted(d.glob("call_*/receipt.json"))
    seams = {json.loads(p.read_text(encoding="utf-8"))["seconds"][0] for p in calls[1:]}
    gtb = [s for s, _, _ in c["segs_l"][1:]]
    sc = [t for t in seams if lab[t] != lab[t - 1]]
    return dict(eval_s=len(ev), stage=sum(j["stage"] for j in ev), short=short, short_hit=hit,
                tp=match(c["gt"], pr), pred=len(pr), gt=len(c["gt"]),
                seams=len(seams), seam_chg=len(sc), seam_spur=sum(not any(abs(b - t) <= 2 for b in gtb) for t in sc))


def agg(rows):
    t = {k: sum(r[k] for r in rows) for k in rows[0]}
    return dict(stage=t["stage"] / t["eval_s"], short=t["short_hit"] / max(1, t["short"]),
                time=2 * t["tp"] / max(1, t["pred"] + t["gt"]), seam_chg=t["seam_chg"] / max(1, t["seams"]),
                seam_spur=t["seam_spur"] / max(1, t["seam_chg"]), seams=t["seams"])


def main(conds, pairs):
    clips = json.loads((HERE / "eval_clips10.json").read_text(encoding="utf-8"))["clips"]
    L = {c["key"]: c for c in C.load(gt_test=True)}
    data = {cond: {k: per_clip(L[k], cond) for k in clips} for cond in conds}
    out = {"conds": {}, "pairs": {}}
    for cond, d in data.items():
        rows = [r for r in d.values() if r]
        if len(rows) == len(clips):
            out["conds"][cond] = {k: round(v, 4) if isinstance(v, float) else v for k, v in agg(rows).items()}
    rng = np.random.default_rng(SEED)
    for a, b in pairs:
        if a not in out["conds"] or b not in out["conds"]:
            continue
        A, Bb = [data[a][k] for k in clips], [data[b][k] for k in clips]
        res = {}
        for m in ("stage", "short", "time"):
            diff = agg(A)[m] - agg(Bb)[m]
            bs = []
            for _ in range(B):
                idx = rng.integers(0, len(clips), len(clips))
                bs.append(agg([A[i] for i in idx])[m] - agg([Bb[i] for i in idx])[m])
            res[m] = dict(diff=round(diff, 4), ci95=[round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)])
        out["pairs"][f"{a} - {b}"] = res
    p = HERE / "runs" / "test" / "lex" / "s14.json"
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"conds": {}, "pairs": {}}
    old["conds"].update(out["conds"]); old["pairs"].update(out["pairs"])
    p.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--conds", nargs="+", required=True)
    ap.add_argument("--pairs", nargs="*", default=[], help="a:b 꼴")
    a = ap.parse_args()
    r = main(a.conds, [tuple(x.split(":")) for x in a.pairs])
    print(json.dumps(r, ensure_ascii=False, indent=1))
