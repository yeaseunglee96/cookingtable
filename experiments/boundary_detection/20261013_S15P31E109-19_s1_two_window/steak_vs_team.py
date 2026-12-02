"""팀원 스테이크 전수 실험(experiments/steak_roi_embeddings_20261013)과 같은 조건 비교.
같은 기준 경계 36개, 같은 ±1·±2초 일대일 매칭, 후보 상한 10/20/30/36. 내 방식은 설정을 이 영상에서 고르지 않았다
(앞뒤 비교 창·NMS는 볶음밥 개발 5편 또는 사전 고정값). 팀원 표는 이 영상에서 3,632개 설정 중 최고값."""
import json, numpy as np
from s1bench import load, pelt_candidates, p1_signal, select_peaks, select_global, uniform, SEC, NMS
from steak_bench import refs_from_timeline, match

a = json.load(open('mr_U84grB8u_-k_annotations.json', encoding='utf-8')); refs = refs_from_timeline(a)
rt = np.array([r['t'] for r in refs]); F, n = load('U84grB8u_-k')
VAR = {
    '균등 간격': lambda k: uniform(n, k),
    '방법론 1 · 흑백 차분 상위 K': lambda k: select_global(F['gray_diff'], k, 6 * SEC),
    'Lab 앞뒤 5초 · ±3초 NMS': lambda k: select_peaks(p1_signal(F, 'lab', 5 * SEC, view='full'), k, NMS),
    'Lab 앞뒤 2초 · ±1초 NMS': lambda k: select_peaks(p1_signal(F, 'lab', 2 * SEC, view='full'), k, 1 * SEC),
    'PELT · Lab (전체 화면)': lambda k: pelt_candidates(F['full_scalar'][:, :6], k),
    'PELT · Lab (팬 영역)': lambda k: pelt_candidates(F['roi_scalar'][:, :6], k),
    'PELT · CLIP': lambda k: pelt_candidates(F['clip'], k),
    'PELT · DINOv2 (팬 영역)': lambda k: pelt_candidates(F['dino_roi'], k),
}
out = {}
for name, fn in VAR.items():
    out[name] = {}
    for k in (10, 20, 30, 36):
        ct = (np.asarray(fn(k)) - 0.5) / SEC; r = {'n_cand': int(len(ct))}
        for tol in (1, 2):
            ur, err = match(ct, rt, tol); R = len(ur) / len(rt); P = len(ur) / max(len(ct), 1)
            r[f'F{tol}'] = 2 * R * P / max(R + P, 1e-9); r[f'R{tol}'] = R; r[f'P{tol}'] = P; r[f'm{tol}'] = len(ur)
        out[name][k] = r
    print(f"{name:24s} " + '  '.join(f"K{k}: ±2 {out[name][k]['F2']:.3f} ({out[name][k]['m2']}/36) ±1 {out[name][k]['F1']:.3f}" for k in (10, 20, 30, 36)))
json.dump(out, open('steak_vs_team.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
