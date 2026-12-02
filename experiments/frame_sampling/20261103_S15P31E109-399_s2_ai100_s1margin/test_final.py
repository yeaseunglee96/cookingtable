"""S15P31E109-399 I: test 70클립 최종 확인(사전 등록 I).

prep : test 클립의 앞 120초 480p 1fps 프레임(prepare.py, 480p만)과 선택 파일 selections/test/{full,S1m3_10,U_S1m3_10,HY4,U_HY4}.json.
       선택 규칙은 dev와 같다(S1m3_10 = dev S1b, U_S1m3_10 = C1b, HY4, U_HY4 = U41).
eval : dev D~H와 같은 공통 마스크로 채점(보완 I-1: 원래 F1·비열등성 판정·호출 시간 추가) → runs/test/compare.csv, verdict.json(부트스트랩 95% 포함).
실행: python test_final.py prep  →  read_luna.py로 판독(--run test)  →  python score.py runs/test --embed  →  python test_final.py eval
"""
import csv
import json
import random
import sys

import prepare
from coverage import load_clips, around, safety, uniform
from analysis_d import HERE, keep, segs_of, bounds_from_segs, tally, match_boundaries

SEL = HERE / "selections" / "test"
OUT = HERE / "runs" / "test"
CONDS = [("1fps 전부", "full"), ("S1 ±3초+10초", "S1m3_10"), ("같은 양 균등", "U_S1m3_10"),
         ("균등4초+S1±1초", "HY4"), ("같은 양 균등(HY4 짝)", "U_HY4")]
LAB = ("emb_label", "emb_label_shuf", "emb_verb", "emb_obj", "emb_desc")
B, SEED = 2000, 20261103


def test_clips():
    return {c["key"]: c for c in load_clips() if c["split"] == "test"}


def prep():
    clips = test_clips()
    prepare.HEIGHTS = (480,)
    prepare.main(sorted(clips))
    SEL.mkdir(parents=True, exist_ok=True)
    sels = {n: {} for _, n in CONDS}
    for k, c in sorted(clips.items()):
        n, a = c["n"], c["s1"]["4"]
        s1 = around(a, 3, n) | safety("10", a, n)
        hy = (set(range(0, n, 4)) | {n - 1}) | around(a, 1, n)
        for nm, r in (("full", set(range(n))), ("S1m3_10", s1), ("U_S1m3_10", uniform(n, len(s1))), ("HY4", hy), ("U_HY4", uniform(n, len(hy)))):
            sels[nm][k] = sorted(t for t in r if t < n)
    secs = sum(c["n"] for c in clips.values())
    for nm, s in sels.items():
        (SEL / f"{nm}.json").write_text(json.dumps(s), encoding="utf-8")
    print(len(clips), "clips", secs, "s", {nm: round(100 * sum(len(v) for v in s.values()) / secs, 1) for nm, s in sels.items()})


def evaluate():
    clips = test_clips()
    keys = sorted(clips)
    scores = {(r["selection"], r["clip"]): r for r in csv.DictReader((OUT / "scores.csv").open(encoding="utf-8"))} if (OUT / "scores.csv").exists() else {}
    gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in keys}
    pred = {nm: {k: bounds_from_segs(segs_of(OUT / k / f"480p_b64_{nm}" / "segments.json"), clips[k]) for k in keys} for _, nm in CONDS}
    ref = pred["full"]

    def stats(nm, ks):
        p = pred[nm]
        g = tally([(p[k], gt[k], clips[k]["n"]) for k in ks])
        tp = sum(len(match_boundaries(p[k], gt[k], 3)) for k in ks)
        short = [(k, s) for k in ks for s, e, _ in clips[k]["segs"][1:] if e - s < 5 and keep(s, clips[k])]
        hits = {k: {r for _, r in match_boundaries(p[k], gt[k], 3)} for k in ks}
        return dict(F1cm=g["F1_cm"], F1raw=g["F1"], recall=tp / g["ref"], precision=tp / g["pred"] if g["pred"] else 0,
                    short=sum(s in hits[k] for k, s in short) / len(short) if short else 0)

    rows = []
    for name, nm in CONDS:
        rec = [json.loads((OUT / k / f"480p_b64_{nm}" / "receipt.json").read_text(encoding="utf-8")) for k in keys]
        secs = sum(clips[k]["n"] for k in keys)
        s = stats(nm, keys)
        errs = [abs(a - b) for k in keys for a, b in match_boundaries(pred[nm][k], gt[k], 5)]
        lat = sorted(json.loads(c.read_text(encoding="utf-8"))["elapsed_s"] for k in keys for c in (OUT / k / f"480p_b64_{nm}").glob("call_*/receipt.json"))
        q = lambda x: lat[min(len(lat) - 1, int(x * len(lat)))]
        lab = {}
        for m in LAB:
            vals = [float(scores[(nm, k)][m]) for k in keys if scores.get((nm, k), {}).get(m) not in (None, "")]
            lab[m] = round(sum(vals) / len(vals), 3) if vals else None
        rows.append(dict(condition=name, frames_pct=round(100 * sum(r["frames"] for r in rec) / secs, 1),
                         input_tokens_per_min=round(sum(r["input_tokens"] for r in rec) / (secs / 60)),
                         recall_gt=round(s["recall"], 3), precision=round(s["precision"], 3), F1cm=round(s["F1cm"], 3), F1raw=round(s["F1raw"], 3),
                         short_recall=round(s["short"], 3), mean_err_s=round(sum(errs) / len(errs), 2) if errs else None,
                         recall_vs_1fps=round(sum(len(match_boundaries(pred[nm][k], ref[k], 3)) for k in keys) / sum(len(ref[k]) for k in keys), 3),
                         calls=len(lat), call_s_p50=q(0.5), call_s_p95=q(0.95), call_s_max=lat[-1],
                         call_s_per_video_min=round(sum(lat) / (secs / 60), 1),
                         gt_boundaries=sum(len(gt[k]) for k in keys), pred=sum(len(pred[nm][k]) for k in keys), **lab))
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "compare.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    rng = random.Random(SEED)
    samples = [[rng.choice(keys) for _ in keys] for _ in range(B)]

    def compare(a, b):
        sa, sb = stats(a, keys), stats(b, keys)
        d = {m: round(sa[m] - sb[m], 3) for m in ("F1cm", "F1raw", "recall", "short")}
        ci = {}
        for m in ("F1cm", "F1raw", "recall", "short"):
            v = sorted(stats(a, s)[m] - stats(b, s)[m] for s in samples)
            ci[m] = [round(v[int(0.025 * B)], 3), round(v[int(0.975 * B) - 1], 3)]
        return d, ci

    out = {}
    for a, b in (("S1m3_10", "U_S1m3_10"), ("HY4", "U_HY4")):
        d, ci = compare(a, b)
        m3 = [d[m] for m in ("F1cm", "recall", "short")]
        v = "S1 이득" if all(x > 0.03 for x in m3) else "S1 손해" if all(x < -0.03 for x in m3) else "구별 안 됨"
        ni = "S1 이득 없음 확인" if ci["F1cm"][1] < 0.03 and ci["F1raw"][1] < 0.03 else "S1 이득 배제 못 함"
        out[f"{a}-{b}"] = dict(diff=d, ci95=ci, verdict=v, verdict_noninferiority=ni)
    d, ci = compare("HY4", "full")
    out["HY4-full"] = dict(diff=d, ci95=ci, verdict="F1 손실 작음" if ci["F1cm"][0] >= -0.05 else "F1 손실")
    (OUT / "verdict.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(r)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    {"prep": prep, "eval": evaluate}[sys.argv[1]]()
