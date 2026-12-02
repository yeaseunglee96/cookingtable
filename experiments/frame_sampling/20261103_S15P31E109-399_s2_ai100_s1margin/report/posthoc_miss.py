"""S15P31E109-399 사후 분석(사전 등록 밖, 2026-11-04): S1 지점의 위치 정확도와 놓친 경계의 성격.

test 70클립 기존 판독만 다시 집계한다(모델 호출 없음). 부트스트랩 구간은 내지 않는다.
- S1 지점(분당 4개) 중 ±3초 안에 정답 경계가 있는 비율, 정답 경계 중 ±3초 안에 S1 지점이 있는 비율
- S1 주변 판독이 보낸 사진의 배분(±3초 창 / 10초 안전 사진 / 틀린 지점 주변)
- 허용 오차 ±1~10초별 경계 재현율, ±3초에서 놓친 경계의 가장 가까운 판독 경계 거리와 그 자리 ±1초 사진 여부
실행(실험 폴더에서): python report/posthoc_miss.py > report/posthoc_miss.txt
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_final import test_clips, CONDS, OUT, SEL
from analysis_d import keep, segs_of, bounds_from_segs, match_boundaries
from coverage import around

clips = test_clips()
keys = sorted(clips)
gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in keys}
N = sum(len(v) for v in gt.values())

sel = json.loads((SEL / "S1m3_10.json").read_text(encoding="utf-8"))
P = Pin = Gin = sent = win_n = bad_n = sh = sh_in = 0
for k in keys:
    c, a = clips[k], clips[k]["s1"]["4"]
    P += len(a)
    Pin += sum(any(abs(p - g) <= 3 for g in gt[k]) for p in a)
    Gin += sum(any(abs(p - g) <= 3 for p in a) for g in gt[k])
    s = set(sel[k])
    win = around(a, 3, c["n"]) & s
    bad = around([p for p in a if not any(abs(p - g) <= 3 for g in gt[k])], 3, c["n"]) & s
    sent += len(s); win_n += len(win); bad_n += len(bad)
    for st, en, _ in c["segs"][1:]:
        if en - st < 5 and keep(st, c):
            sh += 1
            sh_in += any(abs(p - st) <= 3 for p in a)
secs = sum(clips[k]["n"] for k in keys)
print(f"S1 지점 {P}개(분당 {P / secs * 60:.2f}) · 정답 경계 {N}개(분당 {N / secs * 60:.2f})")
print(f"±3초 안에 정답 경계가 있는 S1 지점 {Pin}/{P} = {Pin / P:.3f}")
print(f"±3초 안에 S1 지점이 있는 정답 경계 {Gin}/{N} = {Gin / N:.3f}")
print(f"±3초 안에 S1 지점이 있는 짧은 구간(5초 미만) 시작 {sh_in}/{sh} = {sh_in / sh:.3f}")
print(f"S1 주변 판독 사진 {sent}장: ±3초 창 {win_n}({win_n / sent:.2f}) · 안전 사진 {sent - win_n} · 틀린 지점 주변 {bad_n}({bad_n / sent:.2f})")

for name, nm in CONDS:
    pred = {k: bounds_from_segs(segs_of(OUT / k / f"480p_b64_{nm}" / "segments.json"), clips[k]) for k in keys}
    s = json.loads((SEL / f"{nm}.json").read_text(encoding="utf-8"))
    rec = {t: sum(len(match_boundaries(pred[k], gt[k], t)) for k in keys) / N for t in (1, 2, 3, 5, 8, 10)}
    near = {"<=5": 0, "5-10": 0, ">10": 0}
    miss = seen = 0
    for k in keys:
        hit = {r for _, r in match_boundaries(pred[k], gt[k], 3)}
        for g in gt[k]:
            if g in hit:
                continue
            miss += 1
            d = min((abs(p - g) for p in pred[k]), default=999)
            near["<=5" if d <= 5 else "5-10" if d <= 10 else ">10"] += 1
            seen += any(abs(t - g) <= 1 for t in s[k])
    print(f"{nm}: 재현율 " + " ".join(f"±{t}초 {v:.3f}" for t, v in rec.items())
          + f" | ±3초 놓침 {miss}: 가장 가까운 판독 경계 {near} | 그 자리 ±1초에 사진 있음 {seen}")
