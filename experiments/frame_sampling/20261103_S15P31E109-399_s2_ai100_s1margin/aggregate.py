"""S15P31E109-399: scores.csv를 dev 전체로 모아 사전 등록(preregistration.md) 판정을 낸다.

pooled F1 = 클립 합산 TP·예측·정답으로 계산. 구간은 클립 단위 짝지은 부트스트랩 2,000회(seed 20261103).
실행: python aggregate.py A runs/dev_A   |   python aggregate.py B runs/dev_B --c0 runs/dev_A/<C0 설정 폴더 이름>
"""
import csv
import json
import pathlib
import random
import sys

B, SEED = 2000, 20261103


def load(run):
    rows = list(csv.DictReader((pathlib.Path(run) / "scores.csv").open(encoding="utf-8")))
    by = {}
    for r in rows:
        by.setdefault(f"{r['res']}p_b{r['batch']}_{r['selection']}", {})[r["clip"]] = r
    return by


def tp_counts(r, tol=3):
    """scores.csv의 P·R에서 TP를 되돌린다(예측·정답 개수와 함께)."""
    p, g = int(r["pred_boundaries"]), int(r["gt_boundaries"])
    tp = round(float(r[f"R{tol}"]) * g) if g else round(float(r[f"P{tol}"]) * p)
    return tp, p, g


def pooled(rows, clips, tol=3, rand=False):
    tp = p = g = 0
    for c in clips:
        r = rows[c]
        t, pp, gg = tp_counts(r, tol)
        if rand:  # 같은 수 무작위의 기대 TP = F1rand × (p+g) / 2
            t = float(r[f"F1rand_{tol}"]) * (pp + gg) / 2
        tp, p, g = tp + t, p + pp, g + gg
    return 2 * tp / (p + g) if p + g else 0.0


def boot(fn, clips):
    rng = random.Random(SEED)
    vals = sorted(fn([rng.choice(clips) for _ in clips]) for _ in range(B))
    return round(vals[int(0.025 * B)], 4), round(vals[int(0.975 * B) - 1], 4)


def tokens(rows, clips):
    secs = sum(int(rows[c]["frames"]) for c in clips)
    return round(sum(float(rows[c]["input_tokens_per_min"]) * int(rows[c]["frames"]) / 60 for c in clips) / (secs / 60))


def main():
    stage, run = sys.argv[1], sys.argv[2]
    by = load(run)
    out = {}
    if stage == "A":
        clips = sorted(set.intersection(*[set(v) for v in by.values()]))
        f1 = {k: pooled(v, clips) for k, v in by.items()}
        best = max(f1, key=f1.get)
        for k, v in by.items():
            lo, hi = boot(lambda s, k=k: pooled(by[k], s) - pooled(by[best], s), clips)
            out[k] = dict(F1_3=round(f1[k], 4), F1_1=round(pooled(v, clips, 1), 4), F1_5=round(pooled(v, clips, 5), 4),
                          diff_vs_best=round(f1[k] - f1[best], 4), diff_ci=[lo, hi], input_tokens_per_min=tokens(v, clips),
                          eligible=lo >= -0.03)
        pick = min((k for k in out if out[k]["eligible"]), key=lambda k: out[k]["input_tokens_per_min"])
        out["_decision"] = dict(clips=len(clips), best=best, chosen=pick, rule="하한 ≥ −0.03 중 토큰 최소")
    else:
        c0 = load(pathlib.Path(sys.argv[sys.argv.index("--c0") + 1]).parent)[pathlib.Path(sys.argv[sys.argv.index("--c0") + 1]).name]
        clips = sorted(set(c0).intersection(*[set(v) for v in by.values()]))
        pos = lambda rows, s: (pooled(rows, s) - pooled(rows, s, rand=True)) / (pooled(c0, s) - pooled(c0, s, rand=True))
        frames0 = sum(int(c0[c]["frames"]) for c in clips)
        for k, v in by.items():
            out[k] = dict(F1_3=round(pooled(v, clips), 4), F1rand_3=round(pooled(v, clips, rand=True), 4),
                          position=round(pos(v, clips), 4), frames_pct=round(100 * sum(int(v[c]["frames"]) for c in clips) / frames0, 1),
                          diff_vs_C0_ci=boot(lambda s, v=v: pooled(v, s) - pooled(c0, s), clips),
                          input_tokens_per_min=tokens(v, clips))
        for k in by:
            if k.endswith("S1a") or k.endswith("S1b"):
                u = k[:-3] + "C1" + k[-1]
                ci = boot(lambda s, k=k, u=u: pos(by[k], s) - pos(by[u], s), clips)
                out[k]["position_diff_vs_uniform_ci"] = ci
                out[k]["verdict"] = dict(beats_uniform=ci[0] > 0, no_big_loss=out[k]["diff_vs_C0_ci"][0] >= -0.05,
                                         saves_30=out[k]["frames_pct"] <= 70)
        out["_decision"] = dict(clips=len(clips), C0=pooled(c0, clips))
    (pathlib.Path(run) / f"aggregate_{stage}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
