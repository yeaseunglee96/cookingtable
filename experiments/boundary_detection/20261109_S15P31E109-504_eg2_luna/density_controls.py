"""영상별 경계 수 대조(모델 호출 없음, 파라미터 재선택 없음). python density_controls.py → runs/density_controls.json
잠금 35편 진단: A 변화율을 영상끼리 섞기 1,000번, B 평균 경계 수가 같은 고정 밀도, C k = Luna 변화 수, D 참가자 단위 bootstrap
새 자료 검증: EK100 학습 구간 Luna 판독에 같은 식을 고정 적용
"""
import json, pathlib, random, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import density_cv as dc  # noqa: E402
from density_cv import B, f, lab  # noqa: E402
from ek_eval import annotations, gt_boundaries  # noqa: E402

Q = dict(action=(2, .5), object=(0, .75)); FIX = dict(action=12, object=8); N = 2000; SEED = 20261109
LV = lab.LEVELS


def main_of(C, S):
    return sum(f([C[lv][v] for v in S]) for lv in LV) / 2


def fixed(V):
    return {lv: {x.v: x.counts(x.k("fixed", (FIX[lv],), lv), lv) for x in V} for lv in LV}


def rule(V):
    return {lv: {x.v: x.counts(x.k("A_rate", Q[lv], lv), lv) for x in V} for lv in LV}


def boot(A, R, groups, seed=SEED):
    rng = random.Random(seed); keys = list(groups); xs = []
    for _ in range(N):
        s = [v for _k in (rng.choice(keys) for _ in keys) for v in groups[_k]]
        xs.append(main_of(A, s) - main_of(R, s))
    xs.sort(); return round(xs[50], 4), round(xs[1949], 4)


data = lab.dataset("locked"); V = [dc.Vid(v, x, "b120f") for v, x in data.items()]; vs = [x.v for x in V]; R, A = fixed(V), rule(V); out = dict(ref=round(main_of(R, vs), 4), rule=round(main_of(A, vs), 4))
rng = random.Random(SEED); real = out["rule"] - out["ref"]; sh = []
for _ in range(1000):
    perm = {lv: rng.sample([x.rate[lv] for x in V], len(V)) for lv in LV}; C = {lv: {} for lv in LV}
    for lv in LV:
        for i, x in enumerate(V):
            C[lv][x.v] = x.counts(round((Q[lv][0] + Q[lv][1] * perm[lv][i]) * x.m), lv)
    sh.append(main_of(C, vs) - out["ref"])
sh.sort(); out["A_shuffle"] = dict(real_gain=round(real, 4), shuffle_mean=round(sum(sh) / len(sh), 4), shuffle_p95=round(sh[949], 4), share_at_or_above_real=round(sum(s >= real for s in sh) / len(sh), 4))
mean_d = {lv: sum(A[lv][v][1] for v in vs) / sum(x.m for x in V) for lv in LV}
Cm = {lv: {x.v: x.counts(round(mean_d[lv] * x.m), lv) for x in V} for lv in LV}
out["B_same_mean_fixed"] = dict(mean_per_min={k: round(v, 2) for k, v in mean_d.items()}, main=round(main_of(Cm, vs), 4), rule_minus_this=round(out["rule"] - main_of(Cm, vs), 4), ci95=boot(A, Cm, {v: [v] for v in vs}))
Cc = {lv: {x.v: x.counts(round(x.rate[lv] * x.m), lv) for x in V} for lv in LV}
out["C_k_equals_changes"] = dict(main=round(main_of(Cc, vs), 4), rule_minus_this=round(out["rule"] - main_of(Cc, vs), 4))
parts = {}
for x in V:
    parts.setdefault(x.x["participant"], []).append(x.v)
out["D_participant_bootstrap"] = dict(participants=len(parts), ci95=boot(A, R, parts), video_ci95=boot(A, R, {v: [v] for v in vs}))
print(json.dumps(out, ensure_ascii=False, indent=1), flush=True)

TR = [json.loads(l) for l in (B / "20261102_S15P31E109-375_s1_strength/train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
base = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work/luna_train_b120")
lab.LUNA_RUNS["trn"] = [(str(base.parent), (base.name,))]
ann = annotations(sorted({c["video_id"] for c in TR})); T = {}
for c in TR:
    if not c.get("ok") or not (base / c["clip_id"] / "labels.json").exists() or not (lab.WORK / "emb" / dc.ri.B16 / f"{c['clip_id']}.npy").exists():
        continue
    s0, d = c["source_start_s"], c["dur_s"]; acts = [{**a, "start": a["start"] - s0, "stop": a["stop"] - s0} for a in ann[c["video_id"]] if s0 <= a["start"] < s0 + d]
    T[c["clip_id"]] = dict(duration=float(d), refs=gt_boundaries(acts, float(d)), participant=c["video_id"].split("_")[0])
dev_p = {x["participant"] for x in lab.dataset("dev").values()}; lock_p = {x["participant"] for x in data.values()}
Vt = [dc.Vid(v, x, "trn") for v, x in T.items()]; vt = [x.v for x in Vt]; Rt, At = fixed(Vt), rule(Vt); pt = {}
for x in Vt:
    pt.setdefault(x.x["participant"], []).append(x.v)
tr = dict(clips=len(vt), participants=len(pt), participants_also_in_dev_or_locked=len(set(pt) & (dev_p | lock_p)), ref=round(main_of(Rt, vt), 4), rule=round(main_of(At, vt), 4))
tr["diff"] = round(tr["rule"] - tr["ref"], 4); tr["ci95_clip"] = boot(At, Rt, {v: [v] for v in vt}); tr["ci95_participant"] = boot(At, Rt, pt)
for lv in LV:
    for n, C in (("fixed", Rt), ("rule", At)):
        c = list(C[lv].values()); tp, k, g = [sum(y[i] for y in c) for i in range(3)]; tr[f"{n}_{lv}"] = dict(F=round(f(c), 4), precision=round(tp / k, 4), recall=round(tp / g, 4))
indep = [v for v in vt if T[v]["participant"] not in (dev_p | lock_p)]
tr["independent_participants_clips"] = len(indep)
if indep:
    tr["independent_diff"] = round(main_of(At, indep) - main_of(Rt, indep), 4)
out["train_clips_validation"] = tr
print(json.dumps(tr, ensure_ascii=False, indent=1))
(HERE / "runs" / "density_controls.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
