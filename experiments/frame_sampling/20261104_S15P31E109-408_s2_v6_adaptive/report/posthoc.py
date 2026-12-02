"""S15P31E109-408 사후 분석(모델 호출 0, test 채점 뒤 작성 — 판정에 쓰지 않음).

1. 조건별 라벨 전환 빈도: 채운 1초 라벨에서 '동작 대상'이 바뀌는 횟수(분당)와 정답 경계 밀도.
2. 클립별 F1(k = 정답 수, seed 0~19 평균): U1′ − U1(10클립)과 조건 간 차이의 클립별 퍼짐.
3. 사전 등록에 없던 비교의 부트스트랩 구간(U3 − U2, U1′ − U1).
실행: python report/posthoc.py  →  report/posthoc.txt (score.py가 만든 runs/test/score/cache를 그대로 씀)
"""
import json
import pathlib
import random
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("score408", HERE / "score.py")  # -399에도 score.py가 있어 다른 이름으로 불러온다
sc = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(sc)
CONDS, MAIN_TOL, SEEDS, B, BOOT_SEED = sc.CONDS, sc.MAIN_TOL, sc.SEEDS, sc.B, sc.BOOT_SEED
coverage, cos_change, fill, match_boundaries, pick, zn = sc.coverage, sc.cos_change, sc.fill, sc.match_boundaries, sc.pick, sc.zn

plan = json.loads((HERE / "selections" / "test.json").read_text(encoding="utf-8"))
run = HERE / "runs" / "test"
cache = run / "score" / "cache"
E = np.load(cache / "E.npy"); idx = {t: i for i, t in enumerate(json.loads((cache / "texts.json").read_text(encoding="utf-8")))}
clips = {c["key"]: c for c in coverage.load_clips()}
keys = sorted(plan["region"])
names = CONDS + ["UI3a2F", "U1r"]
out = []
say = lambda *a: out.append(" ".join(str(x) for x in a))

lab = {}
for k in keys:
    lo, hi = plan["region"][k]
    s1 = np.asarray(json.loads((HERE / "selections" / "s1" / f"{k}.json").read_text(encoding="utf-8")))
    for nm in names:
        p = run / k / {"UI3a2F": "UI3a2"}.get(nm, nm) / "labels.json"
        if p.exists():
            lab[(nm, k)] = fill(json.loads(p.read_text(encoding="utf-8")), lo, hi, s1 if nm in ("I3a2", "UI3a2F") else None)

gt = {k: [s - plan["region"][k][0] for s, _ in clips[k]["gt"] if plan["region"][k][0] + 1 < s < plan["region"][k][1] - 1] for k in keys}
minutes = sum(hi - lo for lo, hi in plan["region"].values()) / 60

say("## 1. 라벨 전환 빈도 (채운 1초 라벨에서 '동작 대상'이 바뀌는 횟수)")
say(f"정답 경계: {sum(len(v) for v in gt.values())}개, 분당 {sum(len(v) for v in gt.values()) / minutes:.2f}")
for nm in names:
    ks = [k for k in keys if (nm, k) in lab]
    ch = sum(sum(1 for a, b in zip(lab[(nm, k)], lab[(nm, k)][1:]) if a["vo"] != b["vo"]) for k in ks)
    m = sum(plan["region"][k][1] - plan["region"][k][0] for k in ks) / 60
    say(f"{nm:7s} 클립 {len(ks):2d}  전환 분당 {ch / m:5.2f}")

# 클립별 TP·P·R (seed별)
tp = {}
for (nm, k), rows in lab.items():
    lo = plan["region"][k][0]
    emb = lambda f: E[[idx[r[f]] for r in rows]]
    s = zn(cos_change(emb("vo"))) + zn(cos_change(emb("obj"))) + zn(cos_change(emb("desc")))
    s = np.array([v if not coverage.masked(i + lo, clips[k]["unk"]) else -np.inf for i, v in enumerate(s)])
    for sd in SEEDS:
        p = pick(s + np.random.default_rng(sd).uniform(0, 1e-7, len(rows)), len(gt[k]), len(rows))
        tp[(nm, k, sd)] = (len(match_boundaries(p, gt[k], MAIN_TOL)), len(p), len(gt[k]))


def f1(nm, ks):
    v = []
    for sd in SEEDS:
        a = [tp[(nm, k, sd)] for k in ks]
        t, p, r = (sum(x[i] for x in a) for i in range(3))
        v.append(2 * t / (p + r) if p + r else 0)
    return float(np.mean(v))


def boot(x, y, ks):
    rng = random.Random(BOOT_SEED)
    v = sorted(f1(x, s) - f1(y, s) for s in ([rng.choice(ks) for _ in ks] for _ in range(B)))
    return round(f1(x, ks) - f1(y, ks), 3), round(v[int(.025 * B)], 3), round(v[int(.975 * B) - 1], 3)


say("\n## 2. 클립별 F1 (±3초, k = 정답 수)")
rr = plan["reread_U1"]
d = [f1("U1r", [k]) - f1("U1", [k]) for k in rr]
say("U1′ − U1, 10클립 각각:", [round(x, 3) for x in d])
say(f"  절댓값 중앙 {np.median(np.abs(d)):.3f}, 최대 {max(np.abs(d)):.3f}")
for x, y in (("U3", "U1"), ("U2", "U1"), ("I3a2", "UI3a2")):
    dd = [f1(x, [k]) - f1(y, [k]) for k in keys]
    say(f"{x} − {y}, 37클립 각각: 절댓값 중앙 {np.median(np.abs(dd)):.3f}, 이긴 클립 {sum(v > 0 for v in dd)} / 진 클립 {sum(v < 0 for v in dd)}")
    dr = [f1(x, [k]) - f1(y, [k]) for k in rr]
    say(f"  (같은 10클립에서 절댓값 중앙 {np.median(np.abs(dr)):.3f})")

say("\n## 3. 사전 등록에 없던 비교 (클립 부트스트랩 2000회)")
say("U3 − U2 (37클립): 차이 %.3f, 95%% 구간 %.3f ~ %.3f" % boot("U3", "U2", keys))
say("U1′ − U1 (10클립): 차이 %.3f, 95%% 구간 %.3f ~ %.3f" % boot("U1r", "U1", rr))
say("U3 − U1 (같은 10클립): 차이 %.3f, 95%% 구간 %.3f ~ %.3f" % boot("U3", "U1", rr))
say("UI3a2 − U3 (37클립, 사진 22.5%% 대 33.5%%): 차이 %.3f, 95%% 구간 %.3f ~ %.3f" % boot("UI3a2", "U3", keys))
say("UI3a2F − U3 (37클립): 차이 %.3f, 95%% 구간 %.3f ~ %.3f" % boot("UI3a2F", "U3", keys))
say("UI3a2F − U1 (37클립): 차이 %.3f, 95%% 구간 %.3f ~ %.3f" % boot("UI3a2F", "U1", keys))

(HERE / "report" / "posthoc.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
