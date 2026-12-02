"""팀 라벨이 있는 영상 7편으로 S1 방식 평가. 설정은 볶음밥 개발 5편에서 고른 값 그대로(이 영상들로 고르지 않음).
기준 경계 = 라벨 구간의 시작·끝 시각 전부(영상 양끝 0.5초 이내 제외, 0.6초 이내는 하나로 묶음).
연속 구간이면 '구간 시작 시각'과 같고, 구간 사이 빈틈이 있으면 빈틈의 양끝도 경계로 본다."""
import csv, json, numpy as np
from pathlib import Path
from s1bench import load, pelt_candidates, p1_signal, select_peaks, select_global, uniform, kmeans_boundaries, SEC, NMS
from risotto_bench import M, match

HERE = Path(__file__).parent; REPO = HERE.parents[1]
SETS = {
    '리조또 · 사람(진미리)': {v: REPO / 'video' / f / 'labels_진미리.csv' for v, f in
                         {'R1': '리조또_1080p_07m10s_ca2f567d41c9', 'R2': '리조또_1080p_05m10s_ae125f5dd5b3', 'R3': '리조또_1080p_06m35s_aa528944a4a3'}.items()},
    '청경채볶음 · 사람(작성자 미입력)': {'C1': HERE / 'team_labels/C1.csv'},
    '김치우동 · Codex AI 초안': {v: HERE / f'team_labels/{v}.csv' for v in ('U1', 'U2', 'U3')},
}


def refs(path, duration):
    pts = sorted({float(r[k]) for r in csv.DictReader(path.open(encoding='utf-8-sig')) for k in ('start_s', 'end_s')})
    pts = [t for t in pts if 0.5 < t < duration - 0.5]; out = []
    for t in pts:
        if out and t - out[-1] <= 0.6: continue
        out.append(t)
    return np.array(out)


report = {}
for sname, vids in SETS.items():
    agg = {}; per = {}; total_min = 0
    for v, path in vids.items():
        F, n = load(v); minutes = n / SEC / 60; total_min += minutes
        rt = refs(path, n / SEC)
        for name, fn in M(F, n).items():
            for bname, k in {'분당 3개': max(1, round(3 * minutes)), '정답 수 1배': len(rt)}.items():
                ct = (np.asarray(fn(k)) - 0.5) / SEC
                for tol in (1, 2):
                    ur, err = match(ct, rt, tol)
                    d = agg.setdefault((name, bname, tol), {'tp': 0, 'nr': 0, 'nc': 0})
                    d['tp'] += len(ur); d['nr'] += len(rt); d['nc'] += len(ct)
                    if bname == '정답 수 1배' and tol == 2:
                        P = len(ur) / max(len(ct), 1); R = len(ur) / len(rt)
                        per.setdefault(name, {})[v] = round(2 * P * R / max(P + R, 1e-9), 3)
    res = {}
    for (name, bname, tol), d in agg.items():
        R = d['tp'] / d['nr']; P = d['tp'] / max(d['nc'], 1)
        res.setdefault(name, {})[f'{bname} ±{tol}초'] = {'R': round(R, 3), 'P': round(P, 3), 'F1': round(2 * R * P / max(R + P, 1e-9), 3)}
    nref = agg[next(iter(agg))]['nr']
    report[sname] = {'videos': list(vids), 'minutes': round(total_min, 1), 'n_ref': nref, 'ref_per_min': round(nref / total_min, 2),
                     'results': res, 'per_video_F1_k1_tol2': per}
    print(f'\n[{sname}] {len(vids)}편 {total_min:.1f}분 · 기준 경계 {nref}개 (분당 {nref / total_min:.1f}개)')
    for name, r in sorted(res.items(), key=lambda kv: -kv[1]['정답 수 1배 ±2초']['F1']):
        print(f"{name:22s} F1 ±2초 {r['정답 수 1배 ±2초']['F1']:.3f} ±1초 {r['정답 수 1배 ±1초']['F1']:.3f} | 분당3개 재현율 ±2초 {r['분당 3개 ±2초']['R']:.3f}")
json.dump(report, open(HERE / 'team_bench.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
