"""S15P31E109-345: 초 단위 행위 라벨을 계산 규칙만으로 쇼츠용 구간으로 묶는다(S4 규칙 기준선). 모델 호출 없음.

사람식 단계를 정답으로 쓰지 않는다(2026-10-30 사용자 결정). 대신 같은 파이프라인을 두 번(다른 S3 판독 실행) 돌렸을 때
같은 구간이 나오는가(자기 일관성)와 무작위 대비 향상으로 평가한다.
규칙(키 = 동사 묶음 또는 대상, --key):
1) 초마다 키를 만든다(대상은 빈 값이면 직전 대상을 이어 받음, 쉼(idle·none)은 직전 키를 이어 받음. --absorb-move면 옮기기도).
2) 같은 키가 이어지는 동안 한 구간.
3) min_s초 미만 구간은 길이가 더 긴 이웃에 붙인다(짧은 것부터 반복).
4) (--snap D) 사후 추가: 남은 경계를 ±W초 안의 가장 가까운 S1 KTS 변화점(1fps CLIP, 분당 D개)으로 옮긴다.
   판독은 실행마다 흔들려도 KTS 변화점은 영상에서 계산해 매번 같으므로, 두 실행의 경계가 같은 위치로 모이는지 본다.
실행: python s4_rules.py --a v4lb18-a --b v4lb18-b [--snap 15 --snap-window 2]
"""
import argparse
import itertools
import json
import random

import numpy as np

from evaluate import HERE, SEED, summary
from evaluate_v4 import FAMILY


ABSORB = ("rest",)  # 앞 구간을 이어 받는 동사 묶음. --absorb-move면 ("rest", "move")


def keyseq(rows: list, key: str) -> list:
    out, last_obj, last = [], None, None
    for r in rows:
        v = r.get("verb")
        last_obj = r.get("object") or last_obj
        if FAMILY.get(v) in ABSORB or v is None:
            k = last  # 쉼·실패는 앞 구간을 이어 간다
        elif key == "family":
            k = FAMILY.get(v)
        elif key == "object":
            k = last_obj
        else:  # family+object
            k = f"{FAMILY.get(v)}|{last_obj}"
        out.append(k)
        last = k if k is not None else last
    first = next((k for k in out if k is not None), "start")
    return [k if k is not None else first for k in out]


def segments(keys: list, min_s: int) -> list[list]:
    segs = []
    for t, k in enumerate(keys):
        if segs and segs[-1][2] == k:
            segs[-1][1] = t + 1
        else:
            segs.append([t, t + 1, k])
    while len(segs) > 1:
        i = min(range(len(segs)), key=lambda j: segs[j][1] - segs[j][0])
        if segs[i][1] - segs[i][0] >= min_s:
            break
        left = segs[i - 1] if i > 0 else None
        right = segs[i + 1] if i + 1 < len(segs) else None
        tgt = left if right is None or (left is not None and left[1] - left[0] >= right[1] - right[0]) else right
        if tgt is left:
            left[1] = segs[i][1]
        else:
            right[0] = segs[i][0]
        del segs[i]
        # 붙인 뒤 이웃끼리 키가 같으면 합친다
        j = 1
        while j < len(segs):
            if segs[j][2] == segs[j - 1][2]:
                segs[j - 1][1] = segs[j][1]
                del segs[j]
            else:
                j += 1
    return segs


def snap(edges: list[float], cps: list[float], window: float) -> list[float]:
    out = []
    for e in edges:
        near = [c for c in cps if abs(c - e) <= window]
        out.append(min(near, key=lambda c: (abs(c - e), c)) if near else e)
    return sorted(set(out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="v4lb18-a")
    ap.add_argument("--b", default="v4lb18-b")
    ap.add_argument("--snap", type=int, default=0, help="KTS 분당 변화점 수(0이면 끔)")
    ap.add_argument("--snap-window", type=float, default=2.0)
    ap.add_argument("--selection", default="selection.json")
    # 사후 추가: 판독끼리 엇갈림의 약 70%가 "옮기기"(hold·reach·place 등)와 다른 묶음 사이라, 쇼츠 구간을 만들 때만
    # 옮기기도 앞 활동에 붙인다(초 단위 라벨은 그대로). 같은 구간 길이에서 경계 일관성이 0.04~0.07 오름(README 7절).
    ap.add_argument("--absorb-move", action="store_true")
    a = ap.parse_args()
    global ABSORB
    if a.absorb_move:
        ABSORB = ("rest", "move")
    clips = json.loads((HERE / a.selection).read_text(encoding="utf-8"))
    load = lambda r: [json.loads((HERE / "runs" / r / c["clip_sha256"][:12] / "labels.json").read_text(encoding="utf-8"))
                      for c in clips]
    A, B = load(a.a), load(a.b)
    durations = [c["duration_s"] for c in clips]
    minutes = sum(durations) / 60
    cps = [[] for _ in clips]
    if a.snap:
        from s1_eval import kts, scores
        for i, c in enumerate(clips):
            t1, e1 = scores(np.load(HERE / "cache_signals" / f"{c['clip_sha256'][:12]}.npz"))["_e1"]
            cps[i] = [float(t1[j]) for j in kts(e1, max(1, round(a.snap * c["duration_s"] / 60)))]
    out = []
    for key, min_s in itertools.product(("family", "object", "family+object"), (3, 5, 8, 12, 20)):
        sa = [segments(keyseq(x, key), min_s) for x in A]
        sb = [segments(keyseq(x, key), min_s) for x in B]
        ea = [[float(s[0]) for s in x[1:]] for x in sa]
        eb = [[float(s[0]) for s in x[1:]] for x in sb]
        if a.snap:
            ea = [snap(e, c, a.snap_window) for e, c in zip(ea, cps)]
            eb = [snap(e, c, a.snap_window) for e, c in zip(eb, cps)]
        res = summary(list(zip(eb, ea)), durations, random.Random(SEED))
        row = {"key": key, "min_s": min_s, "segments_per_min_a": round(sum(map(len, sa)) / minutes, 2),
               "segments_per_min_b": round(sum(map(len, sb)) / minutes, 2),
               "mean_len_s": round(sum(durations) / max(1, sum(map(len, sa))), 1), **{k: res[k] for k in res}}
        out.append(row)
        t2 = res["tol_2"]
        print(f"{key:14s} min{min_s:3d}s  seg/min {row['segments_per_min_a']:5.2f}/{row['segments_per_min_b']:5.2f} "
              f"mean {row['mean_len_s']:5.1f}s  F1±2 {t2['f1']:.3f} rand {t2['random_f1_mean']:.3f} gain {t2['gain_over_random']:+.3f} "
              f"ci {res['tol_2_bootstrap_95ci'][0]:.2f}-{res['tol_2_bootstrap_95ci'][1]:.2f}  F1±3 {res['tol_3']['f1']:.3f}", flush=True)
    (HERE / "runs" / f"s4_rules_{a.a}_{a.b}{f'_snap{a.snap}w{a.snap_window:g}' if a.snap else ''}{'_absorbmove' if a.absorb_move else ''}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
