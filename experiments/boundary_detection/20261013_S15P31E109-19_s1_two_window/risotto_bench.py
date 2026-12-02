"""리조또 3편(진미리 사람 라벨, AI 초안 없음)으로 S1 방식 평가. 첫 사람 정답 기준.
설정은 이 영상들로 고르지 않았다(볶음밥 개발 5편 또는 사전 고정값 그대로).
기준 경계: labels_진미리.csv의 구간 시작 시각(첫 구간 제외). 같은 라벨이 이어지는 경계를 뺀 변형도 함께 보고."""
import csv, json, numpy as np
from pathlib import Path
from s1bench import load, pelt_candidates, p1_signal, select_peaks, select_global, uniform, kmeans_boundaries, SEC, NMS


def match(ct, rt, tol):
    """steak_bench.match와 동일(그 모듈은 import 시 스테이크 벤치를 다시 실행하므로 복사)."""
    pairs = sorted((abs(c - r), i, j) for i, c in enumerate(ct) for j, r in enumerate(rt) if abs(c - r) <= tol)
    uc, ur, err = set(), set(), []
    for d, i, j in pairs:
        if i in uc or j in ur: continue
        uc.add(i); ur.add(j); err.append(d)
    return ur, err


REPO = Path(__file__).resolve().parents[2]
VIDS = {'R1': '리조또_1080p_07m10s_ca2f567d41c9', 'R2': '리조또_1080p_05m10s_ae125f5dd5b3', 'R3': '리조또_1080p_06m35s_aa528944a4a3'}


def refs(folder, drop_same):
    rows = list(csv.DictReader((REPO / 'video' / folder / 'labels_진미리.csv').open(encoding='utf-8-sig')))
    return np.array([float(r['start_s']) for p, r in zip(rows, rows[1:]) if not (drop_same and p['label'] == r['label'])])


def M(F, n):
    half = lambda k: np.concatenate([select_global(F['gray_diff'], (k + 1) // 2, 6 * SEC),
                                     select_global(kmeans_boundaries(F['dino_mean'], max(2, k)), k // 2, 6 * SEC)])
    return {
        '균등 간격': lambda k: uniform(n, k),
        '방법론 1 · 흑백 차분 상위 K': lambda k: select_global(F['gray_diff'], k, 6 * SEC),
        '방법론 2 · 임베딩 군집': lambda k: select_global(kmeans_boundaries(F['dino_mean'], max(2, k)), k, 6 * SEC),
        '방법론 3 · 1+2 반반': half,
        'GEBD 앞뒤 5초 · Lab': lambda k: select_peaks(p1_signal(F, 'lab', 5 * SEC, view='full'), k, NMS),
        'GEBD 앞뒤 5초 · HSV': lambda k: select_peaks(p1_signal(F, 'hsv', 5 * SEC), k, NMS),
        'GEBD 앞뒤 5초 · CLIP': lambda k: select_peaks(p1_signal(F, 'clip', 5 * SEC), k, NMS),
        'PELT · Lab': lambda k: pelt_candidates(F['full_scalar'][:, :6], k),
        'PELT · CLIP': lambda k: pelt_candidates(F['clip'], k),
        'PELT · DINOv2': lambda k: pelt_candidates(F['dino_mean'], k),
    }


if __name__ == '__main__':
    out = {}; per = {}
    for drop_same in (False, True):
        key = '라벨 바뀔 때만' if drop_same else '모든 구간 경계'
        agg = {}
        for v, folder in VIDS.items():
            rt = refs(folder, drop_same); F, n = load(v); minutes = n / SEC / 60
            budgets = {'분당 3개': max(1, round(3 * minutes)), '정답 수 1배': len(rt)}
            for name, fn in M(F, n).items():
                for bname, k in budgets.items():
                    ct = (np.asarray(fn(k)) - 0.5) / SEC
                    for tol in (1, 2):
                        ur, err = match(ct, rt, tol)
                        d = agg.setdefault((name, bname, tol), {'tp': 0, 'nr': 0, 'nc': 0, 'err': []})
                        d['tp'] += len(ur); d['nr'] += len(rt); d['nc'] += len(ct); d['err'] += err
                        if bname == '분당 3개' and tol == 2: per.setdefault(key, {}).setdefault(name, {})[v] = round(len(ur) / len(rt), 3)
        res = {}
        for (name, bname, tol), d in agg.items():
            R = d['tp'] / d['nr']; P = d['tp'] / max(d['nc'], 1)
            res.setdefault(name, {})[f'{bname} ±{tol}초'] = {'R': round(R, 3), 'P': round(P, 3), 'F1': round(2 * R * P / max(R + P, 1e-9), 3),
                                                            'mae': round(float(np.mean(d['err'])), 2) if d['err'] else None}
        out[key] = {'n_ref': agg[next(iter(agg))]['nr'], 'results': res, 'per_video_recall_3pm_tol2': per[key]}
        print(f'\n[{key}] 기준 경계 {out[key]["n_ref"]}개')
        for name, r in sorted(res.items(), key=lambda kv: -kv[1]['정답 수 1배 ±2초']['F1']):
            print(f"{name:22s} 분당3개 재현율 ±2초 {r['분당 3개 ±2초']['R']:.3f} | 정답수 F1 ±1초 {r['정답 수 1배 ±1초']['F1']:.3f} ±2초 {r['정답 수 1배 ±2초']['F1']:.3f}")
    json.dump(out, open(Path(__file__).with_name('risotto_bench.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
