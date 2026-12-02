"""S15P31E109-428 최종 보고서용 수치(모델 호출 0). 실행: python report/final_data.py → report/final_data.json
A. 안전 프레임 간격별 효율: S1 지점(7.5초당 1개) + k초 안전 프레임, 중간점, 일정 간격 k초를 같은 잣대로 비교.
   완벽한 판독기를 가정(고른 초에서 정답 라벨을 그대로 읽고 앞 라벨을 이어 씀)해 단계 일치율·경계 시각 F1 상한, 사진 비율,
   4초 미만 정답 구간 중 사진이 한 장도 없는 비율, 클립별 가장 긴 빈 구간의 중앙값을 낸다(시험 20클립).
B. 마진 길이: 실제 판독(지금 지시문, 시험 20클립)에서 S1 지점 ±0초와 ±1초를 같은 장수 일정 간격과 함께 비교.
C. 시간축 예시: 클립 af9cbb996106의 정답·판독 동작 묶음과 보낸 초.
"""
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import coverage as C  # noqa: E402
from coverage import _c399 as K  # noqa: E402
import score as SC  # noqa: E402
import score14 as S14  # noqa: E402
import score_lex as X  # noqa: E402

CLIPS = json.loads((HERE / "eval_clips.json").read_text(encoding="utf-8"))["clips"]
L = {c["key"]: c for c in C.load(gt_test=True)}


def schemes(c):
    n, s1 = c["n"], c["s1"]["8"]
    U = lambda k: set(range(0, n, k)) | {n - 1}
    out = {f"일정 {k}초": U(k) for k in (2, 4, 6, 8, 10, 15)}
    for k in (4, 6, 8, 10, 15):
        out[f"S1 + {k}초"] = K.around(s1, 0, n) | K.safety(str(k), s1, n)
    out["S1 + 중간점"] = K.around(s1, 0, n) | K.safety("mid", s1, n)
    out["S1만"] = K.around(s1, 0, n)
    return out


def oracle(c, sel):
    n = c["n"]
    ref = X.ref_ps(c)
    keep = sorted(t for t in sel if t < n)
    o = [""] * n
    for t in keep:
        o[t] = ref[t]
    for t in range(n):
        if not o[t]:
            o[t] = o[t - 1] if t > keep[0] else o[keep[0]]
    js = [X.judge(a, b) for a, b in zip(ref, o)]
    ev = [j for j in js if j]
    grp = [X.parse(x)[0] or x for x in o]
    pr = [t for t in range(1, n) if grp[t] != grp[t - 1]]
    short = miss = 0
    for s, e, _ in c["segs_l"]:
        a, b = int(s), min(int(np.ceil(e)), n)
        if b > a and e - s < 4:
            short += 1; miss += not any(a <= t < b for t in sel)
    gaps = np.diff(sorted(set(keep) | {-1, n})) - 1
    return dict(n=n, f=len(keep), eval_s=len(ev), stage=sum(j["stage"] for j in ev), tp=S14.match(c["gt"], pr), pred=len(pr),
                gt=len(c["gt"]), short=short, miss=miss, maxgap=int(gaps.max()))


def part_a():
    acc = {}
    for k in CLIPS:
        for name, sel in schemes(L[k]).items():
            if sel:
                acc.setdefault(name, []).append(oracle(L[k], sel))
    out = {}
    for name, rows in acc.items():
        t = {x: sum(r[x] for r in rows) for x in ("n", "f", "eval_s", "stage", "tp", "pred", "gt", "short", "miss")}
        out[name] = dict(frames=round(t["f"] / t["n"], 4), stage=round(t["stage"] / t["eval_s"], 4),
                         time=round(2 * t["tp"] / (t["pred"] + t["gt"]), 4), short_miss=round(t["miss"] / t["short"], 4),
                         maxgap_median=float(np.median([r["maxgap"] for r in rows if r["n"] > 30])), clips=len(rows))
    return out


def part_b():
    conds = ["S1_r8_m0_8", "UC_r8_m0_8", "S1_r8_m1_8", "UC_r8_m1_8", "S1_r8_m0_mid", "UC_r8_m0_mid", "S1_r8_m1_mid", "UC_r8_m1_mid"]
    out = {}
    for cond in conds:
        rows = [S14.per_clip(L[k], cond) for k in CLIPS]
        a = S14.agg(rows)
        sel = json.loads((HERE / "selections" / "test" / f"{cond}.json").read_text(encoding="utf-8"))
        f = sum(len(sel[k]) for k in CLIPS) / sum(L[k]["n"] for k in CLIPS)
        out[cond] = dict(frames=round(f, 4), stage=round(a["stage"], 4), short=round(a["short"], 4), time=round(a["time"], 4))
    return out


def part_c(key="af9cbb996106", conds=("U1", "U8", "UC_r8_m0_8", "S1_r8_m0_8", "S1_r8_m0_mid")):
    c = L[key]
    n = c["n"]
    ref = X.ref_ps(c)
    out = dict(n=n, s1=[float(p) for p in c["s1"]["8"]], gt=[[s, e, X.parse(l)[0] or "기타", l] for s, e, l in c["segs_l"]], rows={})
    for cond in conds:
        d = HERE / "runs" / "test" / key / f"480p_b64_{cond}"
        lab = SC.filled(json.loads((d / "segments.json").read_text(encoding="utf-8")), n)[0]
        sel = json.loads((HERE / "selections" / "test" / f"{cond}.json").read_text(encoding="utf-8"))[key]
        runs, s = [], 0
        for t in range(1, n + 1):
            if t == n or lab[t] != lab[s]:
                runs.append([s, t, X.parse(lab[s])[0] or "기타", lab[s]]); s = t
        out["rows"][cond] = dict(sent=sel, runs=runs, match=round(np.mean([1.0 if (X.judge(a, b) or {}).get("stage") else 0.0
                                                                          for a, b in zip(ref, lab) if X.judge(a, b)]), 3))
    return out


if __name__ == "__main__":
    data = dict(safety=part_a(), margin=part_b(), timeline=part_c())
    (HERE / "report" / "final_data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in data["safety"].items():
        print("A", k, v)
    for k, v in data["margin"].items():
        print("B", k, v)
    print("C", {k: v["match"] for k, v in data["timeline"]["rows"].items()})
