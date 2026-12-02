"""S15P31E109-370: 새 격자 라벨이 S15P31E109-345 최종 방식(lean + 18장) 라벨과 얼마나 같은지, 345 라벨끼리의 반복 일치(천장)와 함께 잰다.
모델 호출 없음. 둘 다 AI 라벨이라 정확도가 아니라 일치도다.
- 초 단위 동사 묶음 일치율(345 evaluate_v4 FAMILY + open·close는 옮기기)
- 경계 F1 ±2초: family 수준과 core 수준(369 evaluate_runs.keys)
실행: python agreement_345.py
"""
import itertools
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIB = HERE.parent / "20261101_S15P31E109-369_ek100_luna_seg"
sys.path.insert(0, str(LIB))
from ek_eval import match_boundaries, pred_from_keys  # noqa: E402
from evaluate_runs import FAMILY, keys  # noqa: E402

GROUPS = {"dev10": ["v4lb18-a", "v4lb18-b", "v4lb18-c", "v4lb18-d"], "heldout11": ["ho2-a", "ho2-b"]}


def rows_of(p):
    rows = json.loads(p.read_text(encoding="utf-8"))
    return [{"verb": r.get("verb"), "object": r.get("object") or ""} for r in rows]


def compare(a, b):
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    fa = [FAMILY.get(r["verb"], "misc") for r in a]
    fb = [FAMILY.get(r["verb"], "misc") for r in b]
    out = {"seconds": n, "family_agree": sum(x == y for x, y in zip(fa, fb)) / n}
    for lv in ("family", "core"):
        pa, pb = pred_from_keys(keys(a, lv), n), pred_from_keys(keys(b, lv), n)
        m = len(match_boundaries(pa, pb, 2.0))
        out[f"{lv}_f1_2"] = (m, len(pa), len(pb))
    return out


def agg(items):
    res = {"pairs": len(items), "family_agree": sum(i["family_agree"] * i["seconds"] for i in items) / sum(i["seconds"] for i in items)}
    for lv in ("family", "core"):
        tp = sum(i[f"{lv}_f1_2"][0] for i in items); s = sum(i[f"{lv}_f1_2"][1] + i[f"{lv}_f1_2"][2] for i in items)
        res[f"{lv}_f1_2"] = 2 * tp / s if s else 0.0
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in res.items()}


def main():
    report = {}
    ours_runs = sorted(p.name for p in (HERE / "runs").iterdir() if p.is_dir())
    for g, runs in GROUPS.items():
        clips = sorted(p.stem for p in (HERE / "ref345" / runs[0]).glob("*.json"))
        ref_vs = []
        report[g] = {"clips": len(clips)}
        for c in clips:
            refs = [rows_of(HERE / "ref345" / r / f"{c}.json") for r in runs]
            ref_vs += [compare(x, y) for x, y in itertools.combinations(refs, 2)]
        report[g]["lean18_vs_lean18 (345 반복, 천장)"] = agg(ref_vs)
        for o in ours_runs:
            vs, n = [], 0
            for c in clips:
                mine = HERE / "runs" / o / f"ai100-{c}" / "summary.json"
                if not mine.exists():
                    continue
                n += 1
                m = rows_of(mine.parent / "labels.json")
                vs += [compare(m, rows_of(HERE / "ref345" / r / f"{c}.json")) for r in runs]
            if vs:
                report[g][f"{o} vs lean18"] = {"clips_done": n, **agg(vs)}
    (HERE / "runs" / "agreement_345.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
