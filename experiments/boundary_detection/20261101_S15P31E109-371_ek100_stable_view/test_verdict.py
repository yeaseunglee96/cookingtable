"""S15P31E109-371 확인 세트 판정(사전 등록 4절). 모델 호출 없음.

dev_choice.json에서 고정한 방법별 수준·min_s를 확인 세트에 그대로 적용하고 gt_action F1±2(micro)를 잰다.
통과 기준(제안 = 120장 v4f, 보수안 = 72장): 기준(18장) 대비 차이 ≥ -0.02, 영상 단위 쌍 부트스트랩 2,000회 95% 하한 ≥ -0.05,
입력 토큰 감소. H1(S1 < Luna)도 같은 부트스트랩으로 차이 구간을 낸다.
실행: python test_verdict.py  →  runs/test_verdict.json
"""
import json
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"))
import evaluate_runs as ev  # noqa: E402
from ek_eval import match_boundaries, pred_from_keys  # noqa: E402
from stable_eval import clip_refs  # noqa: E402

ev.HERE = HERE
TOL, N_BOOT, SEED = 2, 2000, 20261106
TEST_RUN = {"st_b18w640": "tst_b18w640", "st_b120w448_v4f": "tst_b120w448_v4f", "st_b72w448": "tst_b72w448",
            "s1_clip": "s1_clip_w1_d6"}  # S1은 실행 폴더가 밀도별이고 클립 폴더가 따로라 개발·확인이 같은 폴더를 쓴다


def preds(method, choice, videos, info):
    run_dir = HERE / "runs" / TEST_RUN[method]
    dur = {v: info[v]["duration"] for v in videos}
    if method == "s1_clip":
        return {v: [t for t in json.loads((run_dir / v / "pred.json").read_text())["boundaries"] if 1.0 < t < dur[v] - 1.0]
                for v in videos}
    level, m = choice["pred"].split("/min")
    out = {}
    for v in videos:
        rows = ev.dense(json.loads((run_dir / v / "labels.json").read_text(encoding="utf-8")), int(dur[v]))
        out[v] = pred_from_keys(ev.merge_short(ev.keys(rows, level), int(m)), dur[v])
    return out


def counts(pred, ref):
    return {v: (len(match_boundaries(pred[v], ref[v], TOL)), len(pred[v]), len(ref[v])) for v in ref}


def f1(c, vids):
    tp = sum(c[v][0] for v in vids)
    k = sum(c[v][1] for v in vids)
    n = sum(c[v][2] for v in vids)
    return 2 * tp / (k + n) if k + n else 0.0


def main():
    sel = json.loads((HERE / "selection_stable_test.json").read_text(encoding="utf-8"))
    choice = json.loads((HERE / "dev_choice.json").read_text(encoding="utf-8"))["choices"]
    videos = sel["videos"]
    info, refs = clip_refs(sel["clips"])
    ref = {v: refs[v]["action"] for v in videos}
    c = {m: counts(preds(m, choice[m], videos, info), ref) for m in TEST_RUN}
    cost = {m: ev.run_cost(HERE / "runs" / TEST_RUN[m], videos, info) for m in TEST_RUN if m != "s1_clip"}
    rng = random.Random(SEED)
    boots = [[rng.choice(videos) for _ in videos] for _ in range(N_BOOT)]

    def diff(a, b):
        d = sorted(f1(c[a], s) - f1(c[b], s) for s in boots)
        return dict(point=round(f1(c[a], videos) - f1(c[b], videos), 4), lo95=round(d[int(0.025 * N_BOOT)], 4),
                    hi95=round(d[int(0.975 * N_BOOT) - 1], 4))

    out = {"videos": videos, "f1_2_micro": {m: round(f1(c[m], videos), 4) for m in c},
           "pred_per_min": {m: round(sum(x[1] for x in c[m].values()) / (len(videos) * 3), 2) for m in c},
           "ref_per_min": round(sum(x[2] for x in c["s1_clip"].values()) / (len(videos) * 3), 2),
           "cost": cost, "diff_vs_baseline": {}, "verdict": {}}
    base_tok = cost["st_b18w640"]["input_per_min"]
    for m in ("st_b120w448_v4f", "st_b72w448"):
        d = diff(m, "st_b18w640")
        out["diff_vs_baseline"][m] = d
        out["verdict"][m] = dict(pass_point=d["point"] >= -0.02, pass_lo95=d["lo95"] >= -0.05,
                                 fewer_tokens=cost[m]["input_per_min"] < base_tok)
        out["verdict"][m]["PASS"] = all(out["verdict"][m].values())
    out["H1_s1_minus_luna"] = {m: diff("s1_clip", m) for m in ("st_b18w640", "st_b120w448_v4f", "st_b72w448")}
    (HERE / "runs" / "test_verdict.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("f1_2_micro", "pred_per_min", "ref_per_min", "diff_vs_baseline", "verdict",
                                          "H1_s1_minus_luna")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
