"""Gemini 초 단위 동작 상태 판독 소규모 시험.

  python gemini_state.py call  --run g1_pilot --env <비공개 .env> --sheets "불고기1,토마토 파스타 1"
  python gemini_state.py score --run g1_pilot --compare m7_tcn_clip_motion_sig05_saved

16초 클립(2fps, 긴 변 640, 좌상단 원본 시각 표시)마다 클립 안 매초의 상태를 heat/add/stir/flip/still 중 하나로 묻는다.
Gemini 호출·클립 생성은 ../20261021_adding_event_toward90/run.py 함수를 그대로 쓰고(모델 gemini-3.8-flash, thinking medium,
temperature 0), 요청·응답 영수증은 runs/<run>/calls/에 남는다. 정답은 호출에 쓰지 않는다.
"""
import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np

from common import HERE, STATES, prf, sheet_boundaries, sheet_videos, state_track

T90 = HERE.parent / "20261021_adding_event_toward90"
sys.path.insert(1, str(T90))  # toward90 run.py가 같은 폴더의 evaluate.py를 import
_spec = importlib.util.spec_from_file_location("t90run", T90 / "run.py")
t90 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t90)

CLIP_S, FPS, LONG = 16, 2, 640
PROMPT = """This clip comes from a silent cooking video and covers t={a}s to t={b}s; every frame shows its original time as "t=...s" in the top-left corner.
For every whole second t from {a} to {last}, decide what the cook is doing during [t, t+1) and choose exactly one state:
- heat: turning the stove on or off, or preheating the empty pan before any food is cooked
- add: an ingredient, oil, sauce, seasoning or water is being put into the pan or pot
- stir: actively stirring, mixing or scraping the food with a utensil
- flip: flipping the food or shaking/tossing the pan
- still: food is cooking in the pan while nobody stirs, adds or flips
Return JSON only: {{"seconds": [{{"t": <integer>, "state": "heat|add|stir|flip|still"}}]}}"""


def cmd_call(a):
    key = t90.api_key(a.env)
    cache = Path(os.environ["TOWARD90_CACHE"])
    run_dir = HERE / "runs" / a.run
    for v in [v for v in sheet_videos() if v["sheet"] in a.sheets.split(",")]:
        out = run_dir / v["video_id"] / "result.json"
        res = t90.load(out, {"video_id": v["video_id"], "sheet": v["sheet"], "calls": []})
        done = {c["clip"] for c in res["calls"] if c["receipt"]["http_status"] == 200 and t90.parse_json(c["receipt"]["text"] or "")}
        n = int(np.floor(v["duration_s"]))
        for k, a0 in enumerate(range(0, n, CLIP_S)):
            if k in done:
                continue
            b0 = min(a0 + CLIP_S, v["duration_s"])
            clip = t90.make_clip(v["path"], cache / f"{v['video_id']}_st_{a0}_{FPS}_{LONG}.mp4", FPS, LONG, a0, b0)
            assert clip.stat().st_size > 1000, f"클립이 비정상적으로 작음: {clip}"
            prompt = PROMPT.format(a=a0, b=f"{b0:.0f}", last=min(a0 + CLIP_S, n) - 1)
            attempt = sum(c["clip"] == k for c in res["calls"])
            rc = t90.gemini(key, [t90.video_part(clip, FPS), {"text": prompt}], run_dir / "calls" / v["video_id"] / f"clip{k:03d}_a{attempt}", None)
            res["calls"].append({"clip": k, "start_s": a0, "attempt": attempt, "receipt": rc})
            t90.dump(out, res)
            print(v["sheet"], k, a0, rc["http_status"], rc["finish_reason"], (rc.get("usage") or {}).get("totalTokenCount"), flush=True)


def gemini_track(res, n):
    """초별 상태 인덱스(-1 = 응답 없음). 같은 클립의 마지막 성공 응답을 쓴다."""
    y = np.full(n, -1)
    for c in sorted(res["calls"], key=lambda c: c["attempt"]):
        j = t90.parse_json(c["receipt"]["text"] or "") or {}
        for e in (j if isinstance(j, list) else j.get("seconds", [])):  # 일부 응답은 목록만 반환
            try:
                t, s = int(e["t"]), e["state"]
            except Exception:
                continue
            if c["start_s"] <= t < c["start_s"] + CLIP_S and 0 <= t < n and s in STATES:
                y[t] = STATES.index(s)
    for i in range(n):  # 빈 초는 앞 초 상태로
        if y[i] < 0:
            y[i] = y[i - 1] if i > 0 and y[i - 1] >= 0 else STATES.index("still")
    return y


def changes(y):
    return [float(i) for i in range(1, len(y)) if y[i] != y[i - 1]]


def cmd_score(a):
    run_dir = HERE / "runs" / a.run
    vs = {v["video_id"]: v for v in sheet_videos()}
    cmp = np.load(HERE / "runs" / a.compare / "scores.npz") if a.compare else None
    cmp_res = json.loads((HERE / "runs" / a.compare / "result.json").read_text(encoding="utf-8")) if a.compare else None
    rows, gts, P_g, P_m, P_f, tok, calls = [], [], [], [], [], 0, 0
    for p in sorted(run_dir.glob("sha256-*/result.json")):
        res = json.loads(p.read_text(encoding="utf-8"))
        v = vs[res["video_id"]]
        n = int(np.floor(v["duration_s"]))
        gt_state = state_track(v["rows"], n)
        yg = gemini_track(res, n)
        tok += sum((c["receipt"].get("usage") or {}).get("totalTokenCount", 0) for c in res["calls"]); calls += len(res["calls"])
        gt = sheet_boundaries(v["rows"])
        gts.append(gt); P_g.append(changes(yg))
        row = {"sheet": v["sheet"], "seconds": n, "gemini_state_acc": round(float(np.mean(yg == gt_state)), 4),
               "gemini_per_state_recall": {s: round(float(np.mean(yg[gt_state == i] == i)), 3) for i, s in enumerate(STATES) if (gt_state == i).any()}}
        if cmp is not None:
            k = next(k for k in cmp.files if k.startswith("outer|") and f"|{v['video_id']}|prob" in k)
            ym = cmp[k].argmax(1)[:n]
            row["local_state_acc"] = round(float(np.mean(ym == gt_state[:len(ym)])), 4)
            P_m.append(cmp_res["per_video"][v["video_id"]]["pred_tol3"])
            # 결합: 로컬 경계 봉우리 + 로컬 봉우리와 2초 넘게 떨어진 Gemini 상태 전환
            P_f.append(sorted(P_m[-1] + [t for t in P_g[-1] if all(abs(t - q) > 2 for q in P_m[-1])]))
        rows.append(row)
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    print(f"calls {calls}, total tokens {tok}")
    for tol in (1.0, 2.0, 3.0, 5.0):
        line = f"tol {tol:g}: Gemini 상태 전환 P/R/F1 %.3f/%.3f/%.3f" % prf(gts, P_g, tol)
        if P_m:
            line += " | 로컬 M7 %.3f/%.3f/%.3f" % prf(gts, P_m, tol) + " | 결합 %.3f/%.3f/%.3f" % prf(gts, P_f, tol)
        print(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["call", "score"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--env")
    ap.add_argument("--sheets", default="불고기1,토마토 파스타 1")
    ap.add_argument("--compare")
    a = ap.parse_args()
    {"call": cmd_call, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
