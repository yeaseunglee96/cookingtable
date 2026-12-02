"""S15P31E109-428: 사전 등록 6절 판정(모델 호출 0). 실행: python verdict.py runs/<run> → <run>/verdict.json, <run>/summary.csv

조건 값 = 클립 값을 초 수로 가중 평균. 불확실성 = 클립 단위 짝지은 부트스트랩 2,000회(seed 20261105).
emb_label(주 지표)와 emb_lift(= emb_label − 같은 조건의 시간 섞은 바닥, 보조)를 함께 판정한다.
"""
import csv
import json
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent

SEED, B, DELTA = 20261105, 2000, 0.02
BASES = ["r4_m1", "r4_m2", "r8_m1"]
SAFE = ["_8", "_mid"]  # 안전 프레임: 8초마다 · S1 사이 중간점(12절: 안전 프레임 없는 순수 S1은 판정에서 뺌)
PAIRS = [(f"S1_{b}{s}", f"UC_{b}{s}") for b in BASES for s in SAFE]
H2 = ["U2", "U3", "U4"]
ORDER = ["U1", "U2", "U3", "U4"] + [x for p in PAIRS for x in p]


def wmean(rows, key, clips):
    num = sum(rows[c][key] * rows[c]["seconds"] for c in clips)
    return num / sum(rows[c]["seconds"] for c in clips)


def boot(a, b, key, clips):
    clips = [c for c in clips if c in a and c in b]  # 두 조건이 모두 있는 클립만(순수 S1은 후보 0개 클립이 빠짐)
    rng = random.Random(SEED)
    d0 = wmean(a, key, clips) - wmean(b, key, clips)
    ds = []
    for _ in range(B):
        s = [rng.choice(clips) for _ in clips]
        ds.append(wmean(a, key, s) - wmean(b, key, s))
    ds.sort()
    return dict(diff=round(d0, 4), ci95=[round(ds[int(0.025 * B)], 4), round(ds[int(0.975 * B) - 1], 4)])


def main():
    run = pathlib.Path(sys.argv[1])
    by = {}
    for r in csv.DictReader((run / "scores.csv").open(encoding="utf-8")):
        r = {k: (float(v) if k not in ("clip", "cond") and v not in ("", None) else v) for k, v in r.items()}
        r["emb_lift"] = r["emb_label"] - r["emb_label_shuf"]
        by.setdefault(r["cond"], {})[r["clip"]] = r
    order = [c for c in ORDER if c in by]  # 판독이 있는 조건만(dev 시범은 안전 프레임 조건이 없음)
    clips = sorted(by["U1"])
    ev = HERE / "eval_clips.json"  # 12절: 평가 대상 = 팀 시험 20클립
    if run.name == "test" and ev.exists():
        keep = set(json.loads(ev.read_text(encoding="utf-8"))["clips"])
        clips = [c for c in clips if c in keep]
        by = {k: {c: r for c, r in v.items() if c in keep} for k, v in by.items()}  # 조건 값은 그 조건이 있는 클립으로, 비교는 boot()에서 공통 클립으로 계산한다
    out = dict(clips=len(clips), delta=DELTA, conditions={})
    for c in order:
        rs = by[c]
        cl = [x for x in clips if x in rs]
        out["conditions"][c] = {"clips": len(cl), **{k: round(wmean(rs, k, cl), 4) for k in ("emb_label", "emb_label_shuf", "emb_lift", "MoF_exact", "emb_desc", "Edit", "segF1@25_label")}}
        out["conditions"][c].update(frames_pct=round(100 * sum(rs[x]["frames"] for x in cl) / sum(rs[x]["seconds"] for x in cl), 1),
                                    input_tokens=int(sum(rs[x]["input_tokens"] for x in cl)), calls=int(sum(rs[x]["calls"] for x in cl)))
    for c in order:  # 위치 비율 = (조건 − 바닥) ÷ (U1 − 바닥), 바닥은 같은 조건의 섞은 값
        v, u = out["conditions"][c], out["conditions"]["U1"]
        v["position_ratio"] = round(v["emb_lift"] / u["emb_lift"], 3) if u["emb_lift"] else None
    for key in ("emb_label", "emb_lift"):
        res = {}
        for s1, uc in [p for p in PAIRS if p[0] in by and p[1] in by]:
            r = boot(by[s1], by[uc], key, clips)
            lo, hi = r["ci95"]
            r["verdict"] = "S1 이득" if lo > 0 and r["diff"] >= DELTA else ("S1 손해" if hi < 0 else "구별 안 됨")
            res[f"H1 {s1}-{uc}"] = r
        for u in H2:
            r = boot(by[u], by["U1"], key, clips)
            r["verdict"] = "유지" if r["ci95"][0] >= -DELTA else "손실"
            res[f"H2 {u}-U1"] = r
        out[key] = res
    rk = "U1r20" if "U1r20" in by else "U1r"
    if rk in by and by[rk]:
        rc = sorted(set(by[rk]) & set(by["U1"]))
        out["reread"] = dict(cond=rk, clips=len(rc), **boot(by[rk], by["U1"], "emb_label", rc))
    (run / "verdict.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    with (run / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["cond", *out["conditions"]["U1"]])
        w.writeheader(); w.writerows({"cond": c, **v} for c, v in out["conditions"].items())
    print(json.dumps({k: out[k] for k in ("emb_label", "emb_lift")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
