"""단계 대표 장면 고르기: 앱의 60% 지점 vs 판독 기반 (S15P31E109-409). 정의는 preregistration.md.

  python keyframe.py run [클립 ...]   후보 장면을 뽑아 Luna로 판정 → runs/v1/<클립>/result.json
  python keyframe.py score            → runs/v1/results.json

402 실험 폴더의 코드(Luna 호출 loop.ask, 448px 프레임 loop.frame448, 단계 묶기 결과)를 그대로 쓴다.
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
E402 = HERE.parents[1] / "boundary_detection/20261103_S15P31E109-402_feedback_loop"
sys.path.insert(0, str(E402))
import dense as D  # noqa: E402
import fill as F  # noqa: E402
import hybrid as H  # noqa: E402
import loop as L  # noqa: E402

OUT = HERE / "runs" / "v1"
PROMPT = (HERE / "prompt_judge.txt").read_text(encoding="utf-8")
VIDS = list(L.CLIPS) + H.D20 + F.D20C
READ = {**{v: E402 / "runs/dev10_v4_read3" for v in L.CLIPS}, **{v: E402 / "runs/dev20b_v4_read3" for v in H.D20},
        **{v: E402 / "runs/dev20c_v4_read3" for v in F.D20C}}
FOOD = {"cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season", "add",
        "pour", "wash_food", "soak", "drain", "transfer", "arrange"}
QUIET = {"none", "idle", "other"}
MIN_LEN = 3
PER_CALL = 60
METHODS = ("pos60", "pos50", "read")


def longest_run(ts, ok):
    """3초 판독 시각 목록에서 ok인 판독이 가장 길게 이어진 구간 (첫 t, 끝 t+3). 없으면 None."""
    best, cur = None, None
    for t in ts:
        if ok(t):
            cur = (cur[0], t + 3) if cur and t == cur[1] else (t, t + 3)
            if best is None or cur[1] - cur[0] > best[1] - best[0]:
                best = cur
        else:
            cur = None
    return best


def pick_read(s, e, lab):
    ts = [t for t in sorted(lab) if s <= t < e]
    food = [lab[t] for t in ts if lab[t]["verb"] in FOOD]
    if food:
        obj = Counter(str(x.get("object") or "").lower().strip() for x in food).most_common(1)[0][0]
        run = longest_run(ts, lambda t: lab[t]["verb"] in FOOD and str(lab[t].get("object") or "").lower().strip() == obj)
    else:
        run = longest_run(ts, lambda t: lab[t]["verb"] not in QUIET)
    if run is None:
        return None, "pos60"
    a, b = run[0], min(e, run[1])
    return int(min(e - 1, max(s, a + (b - a) // 2))), ("food" if food else "active")


def candidates(v):
    st = json.loads((H.DENSE[v] / "r3" / v / "steps.json").read_text(encoding="utf-8"))["steps"]
    lab = {int(r["t"]): r for r in json.loads((READ[v] / v / "labels.json").read_text(encoding="utf-8"))}
    rows = []
    for i, s in enumerate(st):
        a, b = int(s["start"]), int(s["end"])
        if b - a < MIN_LEN:
            continue
        t60 = int(a + (b - a) * 0.6)
        t50 = int(a + (b - a) * 0.5)
        tr, how = pick_read(a, b, lab)
        rows.append(dict(step=i, name=s["step"], start=a, end=b, t={"pos60": t60, "pos50": t50, "read": tr if tr is not None else t60},
                         read_how=how))
    return rows


def run_clip(v):
    out = OUT / v
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    rows = candidates(v)
    pairs = sorted({(r["step"], r["t"][m]) for r in rows for m in METHODS})  # 같은 초는 한 번만 보여 준다
    rng = random.Random(f"409|{v}")
    rng.shuffle(pairs)  # 방법 이름을 숨기고 순서를 섞는다
    names = {r["step"]: r["name"] for r in rows}
    judged, recs = {}, []
    for g in range(0, len(pairs), PER_CALL):
        part = pairs[g:g + PER_CALL]
        lay = [f'Image {k + 1}: step "{names[sp]}"' for k, (sp, _) in enumerate(part)]
        imgs = [L.frame448(v, t) for _, t in part]
        value = None
        for attempt in range(2):
            value, rec = L.ask(out / f"call{g // PER_CALL:02d}_try{attempt}", PROMPT.replace("{LAYOUT}", "\n".join(lay)), imgs)
            recs.append(rec)
            if isinstance(value, dict) and isinstance(value.get("photos"), list):
                break
        for r in (value or {}).get("photos", []) if isinstance(value, dict) else []:
            if isinstance(r, dict) and isinstance(r.get("id"), (int, float)) and 1 <= int(r["id"]) <= len(part):
                sp, t = part[int(r["id"]) - 1]
                judged[f"{sp}|{t}"] = dict(shows=r.get("shows"), hands=r.get("hands"))
    for r in rows:
        r["judge"] = {m: judged.get(f'{r["step"]}|{r["t"][m]}') for m in METHODS}
    res = dict(clip=v, steps=rows, images=len(pairs), calls=recs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(v, f"단계 {len(rows)} 장면 {len(pairs)} 판정 {len(judged)} 호출 {len(recs)}", flush=True)
    return res


def score():
    sys.stdout.reconfigure(encoding="utf-8")
    res = {v: json.loads((OUT / v / "result.json").read_text(encoding="utf-8")) for v in VIDS}
    f = {"yes": lambda j: j["shows"] == "yes", "yes_or_partial": lambda j: j["shows"] in ("yes", "partial"), "hands": lambda j: j["hands"] is True}

    def rate(m, metric, vs):
        xs = [f[metric](s["judge"][m]) for v in vs for s in res[v]["steps"] if all(s["judge"][k] for k in METHODS)]
        return float(np.mean(xs)) if xs else float("nan"), len(xs)

    table = {m: {metric: dict(zip(("rate", "n"), rate(m, metric, VIDS))) for metric in f} for m in METHODS}
    same = sum(s["t"]["read"] == s["t"]["pos60"] for v in VIDS for s in res[v]["steps"])
    how = Counter(s["read_how"] for v in VIDS for s in res[v]["steps"])
    rng = np.random.default_rng(20261104)
    vids = [v for v in VIDS if res[v]["steps"]]

    def boot(a, b, metric, B=2000):
        bs = []
        for _ in range(B):
            s = [vids[i] for i in rng.integers(0, len(vids), len(vids))]
            bs.append(rate(a, metric, s)[0] - rate(b, metric, s)[0])
        return dict(v=round(rate(a, metric, vids)[0] - rate(b, metric, vids)[0], 4), ci=[round(x, 4) for x in np.nanpercentile(bs, [2.5, 97.5])])

    diffs = {"주: read − pos60 | yes 비율": boot("read", "pos60", "yes")}
    for metric in ("yes_or_partial", "hands"):
        diffs[f"read − pos60 | {metric}"] = boot("read", "pos60", metric)
    diffs["pos50 − pos60 | yes 비율"] = boot("pos50", "pos60", "yes")
    # 판독 기반 장면이 60% 지점과 다른 단계만
    diff_steps = [(v, s) for v in VIDS for s in res[v]["steps"] if s["t"]["read"] != s["t"]["pos60"] and all(s["judge"][k] for k in METHODS)]
    wins = Counter()
    order = {"yes": 2, "partial": 1, "no": 0}
    for v, s in diff_steps:
        a, b = order.get(s["judge"]["read"]["shows"], 0), order.get(s["judge"]["pos60"]["shows"], 0)
        wins["read 나음" if a > b else "pos60 나음" if b > a else "같음"] += 1
    cs = [c for v in VIDS for c in res[v]["calls"]]
    cost = dict(calls=len(cs), images=sum(res[v]["images"] for v in VIDS), wait_s=round(sum(c["elapsed_s"] for c in cs), 1),
                inp=sum(((c.get("usage") or {}).get("input_tokens") or 0) for c in cs), out=sum(((c.get("usage") or {}).get("output_tokens") or 0) for c in cs))
    out = dict(clips=len(VIDS), steps=sum(len(res[v]["steps"]) for v in VIDS), read_same_as_pos60=same, read_how=dict(how), table=table,
               diffs=diffs, read_vs_pos60_when_different=dict(wins, n=len(diff_steps)), cost=cost)
    (OUT / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "run":
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "6"))) as pool:
            list(pool.map(run_clip, sys.argv[2:] or VIDS))
    elif sys.argv[1] == "score":
        score()
