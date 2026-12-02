"""S15P31E109-369: 판독 실행(runs/<run>/<video>/labels.json)과 S1 신호를 EK100 사람 정답으로 채점한다. 모델 호출 없음.

예측 수준(사전 등록):
- action: (verb, object)가 바뀌는 곳. object 빈 값은 그대로 둔다(345 v4 segments와 같음).
- verb: verb가 바뀌는 곳.
- object: 대상이 바뀌는 곳(빈 값은 직전 대상을 이어 받음).
후처리(사전 등록, 개발 세트에서 고르고 확인 세트에 그대로 적용): min_s ∈ {1, 2, 3}. min_s초 미만 구간을 더 긴 이웃에 붙인다(1 = 후처리 없음).
비용: 영상 1분당 입력 토큰(캐시 포함 전체)·캐시 제외 입력·출력, 영상 1분당 모델 대기 시간과 실제 경과 시간.
실행: python evaluate_runs.py --selection selection_dev.json --runs b18w640 b36w640 ...
"""
import argparse
import json
import pathlib

from ek_eval import annotations, gt_boundaries, per_video_f1, pred_from_keys, score, video_info

HERE = pathlib.Path(__file__).resolve().parent
WORK = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work")
LEVELS = ("action", "verb", "family", "object", "core", "core_m", "core_mm", "core_mwm", "core_f", "core_mwm_f")
# 사후 추가(2026-11-01, 회사 정답 오탐 분석 fp_by_transition.py 뒤): core = 손 이동·도구·물·기타 묶음은 앞 구간을 이어 받고
# 나머지(손질·섞기·투입·쉼)의 묶음이 바뀌는 곳만 경계. 요리 단위 분할(split A로 고르고 B로 확인)로만 판정한다.
ABSORB = ("move", "tool", "water", "misc")
# 같은 사후 규칙의 변형(이어 받는 묶음만 다름). split A에서 고르고 B에서 확인.
ABSORB_SETS = {"core": ABSORB, "core_m": ("move",), "core_mm": ("move", "misc"), "core_mwm": ("move", "water", "misc"),
               "core_f": ABSORB, "core_mwm_f": ("move", "water", "misc")}
# 사후 추가(2026-11-01 03:05, 회사 정답 뒤집기 재현율 0.06 분석 뒤): *_f는 flip을 섞기 묶음에서 떼어 따로 센다.
SPLIT_FLIP = ("core_f", "core_mwm_f")
MIN_S = (1, 2, 3)
MIN_S_COARSE = (1, 2, 3, 5, 8)  # 로보터블 회사 정답(분당 약 5개, 거친 단계)용. 결과 전 추가(README 3절)
FAMILY = {**{v: "prep" for v in ("cut", "peel", "tear", "grate")},
          **{v: "mix" for v in ("stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat")},
          **{v: "add" for v in ("season", "add", "pour")},
          **{v: "water" for v in ("wash_food", "soak", "drain", "wash_tool", "wipe", "faucet")},
          **{v: "move" for v in ("reach", "grasp", "lift", "carry", "place", "transfer", "arrange", "hold", "open", "close")},
          **{v: "tool" for v in ("lid", "heat")},
          **{v: "misc" for v in ("discard", "inspect", "other")},
          **{v: "rest" for v in ("idle", "none")}}  # 345 evaluate_v4.FAMILY + open·close(옮기기 묶음)


def keys(rows: list, level: str) -> list:
    if level == "action":
        return [f"{r.get('verb')}|{r.get('object')}" for r in rows]
    if level == "verb":
        return [r.get("verb") for r in rows]
    if level == "family":
        return [FAMILY.get(r.get("verb"), "misc") for r in rows]
    if level in ABSORB_SETS:
        absorb = ABSORB_SETS[level]
        out, last = [], None
        for r in rows:
            f = FAMILY.get(r.get("verb"), "misc")
            if level in SPLIT_FLIP and r.get("verb") == "flip":
                f = "flip"
            if f in absorb or r.get("verb") is None:
                f = last if last is not None else f
            out.append(f)
            last = f
        return out
    out, last = [], None
    for r in rows:
        last = r.get("object") or last
        out.append(last)
    return out


def dense(rows: list, n: int) -> list:
    """띄엄띄엄 판독한 실행: 판독하지 않은 초는 가장 가까운 판독 초의 라벨(같으면 앞쪽)을 쓴다. 1fps 실행은 그대로."""
    by = {int(r["t"]): r for r in rows}
    if len(by) >= n or not by:
        return rows
    ts = sorted(by)
    import bisect
    out = []
    for t in range(n):
        i = bisect.bisect_left(ts, t)
        cand = [ts[j] for j in (i - 1, i) if 0 <= j < len(ts)]
        best = min(cand, key=lambda x: (abs(x - t), x))
        out.append({**by[best], "t": t})
    return out


def merge_short(keys_: list, min_s: int) -> list:
    if min_s <= 1:
        return keys_
    segs = []
    for k in keys_:
        if segs and segs[-1][0] == k:
            segs[-1][1] += 1
        else:
            segs.append([k, 1])
    while len(segs) > 1:
        i = min(range(len(segs)), key=lambda j: segs[j][1])
        if segs[i][1] >= min_s:
            break
        left = segs[i - 1] if i > 0 else None
        right = segs[i + 1] if i + 1 < len(segs) else None
        tgt = left if right is None or (left is not None and left[1] >= right[1]) else right
        tgt[1] += segs[i][1]
        segs.pop(i)
        j = 0  # 이웃이 같은 키가 되면 합친다
        while j < len(segs) - 1:
            if segs[j][0] == segs[j + 1][0]:
                segs[j][1] += segs[j + 1][1]; segs.pop(j + 1)
            else:
                j += 1
    out = []
    for k, n in segs:
        out += [k] * n
    return out


def run_cost(run_dir: pathlib.Path, videos: list, info: dict) -> dict:
    tot = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "model_wait_s": 0.0, "wall_s": 0.0,
           "calls": 0, "failed_seconds": 0}
    for v in videos:
        s = json.loads((run_dir / v / "summary.json").read_text(encoding="utf-8"))
        for k in tot:
            tot[k] += s.get(k, 0)
    mins = sum(info[v]["duration"] for v in videos) / 60
    return {"video_minutes": round(mins, 2), **{k: tot[k] for k in ("calls", "failed_seconds")},
            "input_per_min": round(tot["input_tokens"] / mins), "uncached_input_per_min":
            round((tot["input_tokens"] - tot["cached_input_tokens"]) / mins), "output_per_min": round(tot["output_tokens"] / mins),
            "model_wait_s_per_min": round(tot["model_wait_s"] / mins, 1), "wall_s_per_min_serial": round(tot["wall_s"] / mins, 1)}


def evaluate_run(run: str, videos: list, info: dict, refs: dict, min_grid=MIN_S) -> dict:
    run_dir = HERE / "runs" / run
    if any((run_dir / v / "pred.json").exists() for v in videos):  # S1처럼 경계를 바로 낸 실행(토큰 0)
        done = [v for v in videos if (run_dir / v / "pred.json").exists()]
        dur = {v: info[v]["duration"] for v in done}
        pred = {v: [t for t in json.loads((run_dir / v / "pred.json").read_text())["boundaries"] if 1.0 < t < dur[v] - 1.0]
                for v in done}
        out = {"run": run, "videos": done, "missing": [v for v in videos if v not in done], "cost": None, "scores": {}}
        for gl in refs[done[0]]:
            ref = {v: refs[v][gl] for v in done}
            res = score(pred, ref, dur)
            res["per_video_f1_2s"] = per_video_f1(pred, ref)
            out["scores"][f"boundary/min1/gt_{gl}"] = res
        return out
    done = [v for v in videos if (run_dir / v / "summary.json").exists()]
    dur = {v: info[v]["duration"] for v in done}
    out = {"run": run, "videos": done, "missing": [v for v in videos if v not in done], "cost": run_cost(run_dir, done, info) if done else None,
           "scores": {}}
    rows = {v: dense(json.loads((run_dir / v / "labels.json").read_text(encoding="utf-8")), int(dur[v])) for v in done}
    for level in LEVELS:
        for m in min_grid:
            pred = {v: pred_from_keys(merge_short(keys(rows[v], level), m), dur[v]) for v in done}
            for gl in refs[done[0]]:
                ref = {v: refs[v][gl] for v in done}
                res = score(pred, ref, dur)
                res["per_video_f1_2s"] = per_video_f1(pred, ref)
                out["scores"][f"{level}/min{m}/gt_{gl}"] = res
    return out


def table(results: list) -> str:
    lines = ["| run | pred | GT | 분당 예측/정답 | P | R | F1±1 | F1±2 (무작위) | F1±3 | 입력/분 | 캐시제외/분 | 대기초/분 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        c = r["cost"] or {}
        for k, s in r["scores"].items():
            lv, m, gl = k.split("/")
            if gl == "gt_object" and lv != "object":
                continue
            p2 = s["2"]
            lines.append(f"| {r['run']} | {lv}/{m} | {gl[3:]} | {s['pred_per_min']:.1f}/{s['ref_per_min']:.1f} | {p2['precision']:.2f} | "
                         f"{p2['recall']:.2f} | {s['1']['f1']:.3f} | {p2['f1']:.3f} ({p2['random_f1_mean']:.3f}) | {s['3']['f1']:.3f} | "
                         f"{c.get('input_per_min', '')} | {c.get('uncached_input_per_min', '')} | {c.get('model_wait_s_per_min', '')} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selection", required=True)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    sel = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    videos = sel["videos"]
    if "meta" in sel:  # 로보터블 회사 정답 시트
        from robotable_gt import boundaries
        info = {v: {"duration": sel["meta"][v]["duration_s"]} for v in videos}
        refs = {v: {"company": boundaries(sel["meta"][v]["sheet"], info[v]["duration"])[0]} for v in videos}
        grid = MIN_S_COARSE
    else:
        info, ann = video_info(), annotations(videos)
        refs = {v: gt_boundaries(ann[v], info[v]["duration"]) for v in videos}
        grid = MIN_S
    results = [evaluate_run(r, videos, info, refs, grid) for r in a.runs]
    name = a.out or f"eval_{pathlib.Path(a.selection).stem}_{'_'.join(a.runs)}"[:120]
    (HERE / "runs" / f"{name}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(table(results))


if __name__ == "__main__":
    main()
