"""대상 이름 정확도별 상한 곡선(모델 호출 없음, 개발 23편만). 교체 구간 일부만 사람 명사로 바꾼다.
python upper_curve.py → runs/upper_curve.json
all: 겹치는 주석이 있는 구간 중 p만큼 교체 / diff: 그중 Luna 이름과 사람 명사가 다른 구간 중 p만큼 교체
"""
import collections, json, pathlib, random, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
from ek_eval import annotations  # noqa: E402

FRACS, SEEDS = (0.25, 0.5, 0.75), (1, 2, 3)
stable = json.loads((B / "20261101_S15P31E109-371_ek100_stable_view/selection_stable_dev.json").read_text(encoding="utf-8"))["clips"]
data = lab.dataset("dev")
src = {v: (stable[v]["video_id"], stable[v]["start_s"]) if v in stable else (v, 0.0) for v in data}
ann = annotations(sorted({x[0] for x in src.values()}))
RUNS = {}
for v in data:
    vid, s0 = src[v]; rows = sorted(lab.luna_rows(v, "b120f"), key=lambda r: int(r["t"])); i = 0; L = []
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and rows[j + 1].get("object") == rows[i].get("object"):
            j += 1
        a0, a1 = int(rows[i]["t"]) + s0, int(rows[j]["t"]) + 1 + s0; ov = collections.Counter()
        for a in ann[vid]:
            o = min(a1, a["stop"]) - max(a0, a["start"])
            if o > 0:
                ov[a["noun"]] += o
        L.append((i, j, ov.most_common(1)[0][0] if ov else None)); i = j + 1
    RUNS[v] = (rows, L)
ref = lab.curve({v: ri.lfuse(v, ("b120f",)) for v in data}, data, with_random=False)[0]["main"]
res = dict(ref=ref, arms={})
for fam in ("all", "diff"):
    for p in FRACS:
        vals = []
        for seed in SEEDS:
            rng = random.Random(seed); kind = f"gt_{fam}_{int(p * 100)}_{seed}"; lab.LUNA_RUNS[kind] = [(f"{HERE.name}/runs/upper", (kind,))]
            for v in data:
                rows, L = RUNS[v]; out = [dict(r) for r in rows]
                pool = [x for x in L if x[2] and (fam == "all" or x[2] != rows[x[0]].get("object"))]
                for i, j, name in rng.sample(pool, round(p * len(pool))):
                    for k in range(i, j + 1):
                        out[k]["object"] = name
                d = HERE / "runs" / "upper" / kind / v; d.mkdir(parents=True, exist_ok=True)
                (d / "labels.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            vals.append(lab.curve({v: ri.lfuse(v, (kind,)) for v in data}, data, with_random=False)[0]["main"])
        m = sum(vals) / len(vals); res["arms"][f"{fam}_{int(p * 100)}"] = dict(mains=vals, mean=round(m, 4), gain=round(m - ref, 4)); print(fam, p, vals, round(m - ref, 4), flush=True)
(HERE / "runs" / "upper_curve.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
