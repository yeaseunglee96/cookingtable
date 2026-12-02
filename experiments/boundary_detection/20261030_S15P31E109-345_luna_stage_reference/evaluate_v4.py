"""S15P31E109-345 v4: 행위 타임라인의 자기 일관성을 수준·종류별로 잰다. 모델 호출 없음.

README 7절 "v4 사전 등록"의 정의를 그대로 따른다.
- 수준: 행위(verb|object) · 동사 · 동사 묶음 · 대상(빈 값 제외, 직전의 비어 있지 않은 대상과 비교)
- 경계 종류: 깜빡임(2초 미만 구간을 사이에 둔 A-B-A) · 짧은 전환(옆 구간 하나가 2초 미만) · 지속 전환(양옆 2초 이상)
- 종류별 일관성: 두 실행에서 같은 종류로 분류된 경계끼리만 비교한 F1(각 실행이 자기 라벨로 종류를 정함)
- 초 단위 일치율·Cohen κ(동사, 동사 묶음)
실행: python evaluate_v4.py --runs v4-a v4-c v4-d  → runs/consistency_v4.json (다른 실행 조합은 consistency_<runs>.json)
"""
import argparse
import collections
import itertools
import json
import pathlib
import random

from evaluate import HERE, SEED, summary

FAMILY = {**{v: "prep" for v in ("cut", "peel", "tear", "grate")},
          **{v: "mix" for v in ("stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat")},
          **{v: "add" for v in ("season", "add", "pour")},
          **{v: "water" for v in ("wash_food", "soak", "drain", "wash_tool", "wipe", "faucet")},
          **{v: "move" for v in ("reach", "grasp", "lift", "carry", "place", "transfer", "arrange", "hold")},
          **{v: "tool" for v in ("lid", "heat")},
          **{v: "misc" for v in ("discard", "inspect", "other")},
          **{v: "rest" for v in ("idle", "none")}}
LEVELS = ("action", "verb", "family", "object")
KINDS = ("flicker", "short", "sustained")
SHORT_S = 2


def keys(rows: list, level: str) -> list:
    if level == "action":
        return [f"{r.get('verb')}|{r.get('object')}" for r in rows]
    if level == "verb":
        return [r.get("verb") for r in rows]
    if level == "family":
        return [FAMILY.get(r.get("verb"), "fail") for r in rows]
    out, last = [], None  # object: 빈 값은 직전 대상을 이어 받는다
    for r in rows:
        last = r.get("object") or last
        out.append(last)
    return out


def segments_of(k: list) -> list[tuple[int, int, object]]:
    segs = []
    for t, v in enumerate(k):
        if segs and segs[-1][2] == v:
            segs[-1][1] = t + 1
        else:
            segs.append([t, t + 1, v])
    return [tuple(s) for s in segs]


def kinded_boundaries(k: list) -> dict[str, list[float]]:
    segs = segments_of(k)
    out = {kind: [] for kind in KINDS}
    for i in range(1, len(segs)):
        left, right = segs[i - 1], segs[i]
        flick = (right[1] - right[0] < SHORT_S and i + 1 < len(segs) and segs[i + 1][2] == left[2]) or \
                (left[1] - left[0] < SHORT_S and i >= 2 and segs[i - 2][2] == right[2])
        if flick:
            out["flicker"].append(float(right[0]))
        elif min(left[1] - left[0], right[1] - right[0]) < SHORT_S:
            out["short"].append(float(right[0]))
        else:
            out["sustained"].append(float(right[0]))
    return out


def kappa(a: list, b: list) -> tuple[float, float]:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    pe = sum(ca[v] * cb[v] for v in ca) / (n * n)
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", default=["v4-a", "v4-b", "v4-c"])
    ap.add_argument("--selection", default="selection.json")
    a = ap.parse_args()
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    durations = [c["duration_s"] for c in clips]
    rows = {r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                for c in clips] for r in a.runs}
    rng = random.Random(SEED)
    out = {"runs": a.runs, "minutes": round(sum(durations) / 60, 2), "density_per_min": {}, "kind_share": {}, "pairs": {}}
    minutes = sum(durations) / 60
    for r in a.runs:
        for lv in LEVELS:
            kb = [kinded_boundaries(keys(x, lv)) for x in rows[r]]
            tot = {k: sum(len(b[k]) for b in kb) for k in KINDS}
            out["density_per_min"][f"{r}:{lv}"] = {k: round(v / minutes, 2) for k, v in tot.items()} | {
                "all": round(sum(tot.values()) / minutes, 2)}
    for ra, rb in itertools.combinations(a.runs, 2):
        pair = {}
        for lv in LEVELS:
            ka = [kinded_boundaries(keys(x, lv)) for x in rows[ra]]
            kb = [kinded_boundaries(keys(x, lv)) for x in rows[rb]]
            every = lambda kk: [sorted(t for k in KINDS for t in b[k]) for b in kk]
            res = {"all": summary(list(zip(every(kb), every(ka))), durations, rng)}
            for kind in KINDS:
                res[kind] = summary([(b[kind], x[kind]) for b, x in zip(kb, ka)], durations, rng)
            # 지속 전환(정답 쪽)을 상대 실행의 모든 경계가 얼마나 잡는가(종류를 따지지 않는 재현율)
            res["sustained_recall_by_all"] = summary([(e, x["sustained"]) for e, x in zip(every(kb), ka)], durations, rng)
            # 사후 추가(v4-a·c 결과를 본 뒤): 종류 분류가 실행마다 흔들려(옆 구간 2초 경계) 종류끼리 F1은 낮게 나온다.
            # 그래서 모든 종류에 대해 "한쪽의 그 종류 경계를 상대의 모든 경계가 잡는 재현율"을 함께 낸다.
            for kind in ("flicker", "short"):
                res[f"{kind}_recall_by_all"] = summary([(e, x[kind]) for e, x in zip(every(kb), ka)], durations, rng)
            pair[lv] = res
        for lv in ("verb", "family"):
            fa = sum((keys(x, lv) for x in rows[ra]), [])
            fb = sum((keys(x, lv) for x in rows[rb]), [])
            n = min(len(fa), len(fb))
            po, kp = kappa(fa[:n], fb[:n])
            pair[f"per_second_{lv}"] = {"agreement": po, "kappa": kp, "seconds": n}
        out["pairs"][f"{ra}~{rb}"] = pair
    # 실행 이름을 파일 이름에 넣는다(처음엔 consistency_v4.json 하나라 다른 실행 평가가 v4 결과를 덮어썼다).
    path = HERE / "runs" / ("consistency_v4.json" if a.runs == ["v4-a", "v4-c", "v4-d"] else f"consistency_{'_'.join(a.runs)}.json")
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for p, pair in out["pairs"].items():
        print(p)
        for lv in LEVELS:
            line = "  ".join(f"{k}:{pair[lv][k]['tol_2']['f1']:.3f}(+{pair[lv][k]['tol_2']['gain_over_random']:.2f})"
                             for k in ("all",) + KINDS)
            print(f"  {lv:7s} {line}")
        print("  per-second verb agree %.3f k %.3f | family agree %.3f k %.3f" % (
            pair["per_second_verb"]["agreement"], pair["per_second_verb"]["kappa"],
            pair["per_second_family"]["agreement"], pair["per_second_family"]["kappa"]))


if __name__ == "__main__":
    main()
