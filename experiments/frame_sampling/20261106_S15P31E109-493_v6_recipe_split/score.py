"""두 팔(runs/a_v4f_e3, runs/b_v6)의 app_steps.json을 짝지어 비교한다 (S15P31E109-470). 모델 호출 없음.

  python score.py            → runs/compare.json

지표 정의와 판정 기준은 preregistration.md와 같다.
"""
from __future__ import annotations

import json
import os
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
CFG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
# -493: arms and metric come from the environment: ARMS="<run dir a>,<run dir b>" (paths under BASE), METRIC=near_human|near_any,
# SET=explore|confirm picks the paired video list. Defaults keep the -470 behaviour.
A, B = (os.environ.get("ARMS") or "a_v4f_e3,b_v6").split(",")
METRIC = os.environ.get("METRIC", "near_human")
MARGIN = -0.05      # 비열등 한계: B − A의 95% 구간 아래 끝이 이보다 커야 한다
BOOT, SEED = 10000, 493   # -493 사전 등록
# -470 2차: RUN_TAG=astra reads runs/astra/<arm> and writes runs/astra/compare.json (1차는 runs/<arm>)
BASE = HERE / "runs" / os.environ["RUN_TAG"] if os.environ.get("RUN_TAG") else HERE / "runs"


def rows(arm: str) -> dict[str, dict]:
    out = {}
    for d in (BASE / arm).iterdir():
        f = d / "app_steps.json"
        if f.exists():
            out[d.name] = json.loads(f.read_text(encoding="utf-8"))
    return out


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def main():
    ra, rb = rows(A), rows(B)
    keys = [v["key"] for v in (CFG["videos"] if os.environ.get("SET", "explore") == "explore" else CFG["confirm"])]
    both = [k for k in keys if k in ra and k in rb and ra[k]["ok"] and rb[k]["ok"]
            and ra[k][METRIC]["read"] is not None and rb[k][METRIC]["read"] is not None]
    diffs = [rb[k][METRIC]["read"] - ra[k][METRIC]["read"] for k in both]
    rnd = random.Random(SEED)
    boot = sorted(mean([diffs[rnd.randrange(len(diffs))] for _ in diffs]) for _ in range(BOOT)) if diffs else []
    ci = (boot[int(0.025 * BOOT)], boot[int(0.975 * BOOT) - 1]) if boot else (None, None)
    trusted = {arm: sum(1 for k in keys if k in r and r[k]["ok"]) for arm, r in ((A, ra), (B, rb))}
    verdict = ("판단 불가(짝지은 영상 5편 미만)" if len(both) < 5 else
               "비열등" if ci[0] > MARGIN and trusted[B] >= trusted[A] else
               "비열등 아님" if ci[0] <= MARGIN else "점수는 비열등, 믿을 수 있는 영상 수는 줄어듦")
    per = [dict(key=k, dish=ra.get(k, rb.get(k, {})).get("dish"),
                a=dict(ok=ra.get(k, {}).get("ok"), reason=ra.get(k, {}).get("reason"), steps=len(ra.get(k, {}).get("read_steps", [])),
                       near=ra.get(k, {}).get(METRIC, {}).get("read"), cooking_share=ra.get(k, {}).get("cooking_share")),
                b=dict(ok=rb.get(k, {}).get("ok"), reason=rb.get(k, {}).get("reason"), steps=len(rb.get(k, {}).get("read_steps", [])),
                       near=rb.get(k, {}).get(METRIC, {}).get("read"), cooking_share=rb.get(k, {}).get("cooking_share")))
           for k in keys + [c["key"] for c in CFG.get("control", [])]]
    cost = {arm: dict(calls=sum(x["calls"] for x in r.values()), tokens=sum(x["tokens"] for x in r.values()),
                      agy_s=sum(x["agy_s"] for x in r.values())) for arm, r in ((A, ra), (B, rb))}
    out = dict(primary=dict(metric=f"{METRIC}.read (단계 시작점이 사람 라벨 지점 ±5초 안에 드는 비율)", arms=[A, B], paired_videos=both,
                            mean_a=mean([ra[k][METRIC]["read"] for k in both]), mean_b=mean([rb[k][METRIC]["read"] for k in both]),
                            diff_b_minus_a=mean(diffs), ci95=ci, margin=MARGIN, verdict=verdict),
               trusted=trusted, mean_steps={A: mean([len(ra[k]["read_steps"]) for k in both]), B: mean([len(rb[k]["read_steps"]) for k in both])},
               cost=cost, per_video=per)
    (BASE / os.environ.get("OUT", "compare.json")).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("primary", "trusted", "mean_steps", "cost")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
