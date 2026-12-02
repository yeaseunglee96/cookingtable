"""그림 1: 1단계(저수준 36차원 · KTS) 영상별 처리 시간, runs/s1_jobs1/run.json 에서 그린다(모델 호출 없음).

    python report/make_figure.py
"""
import csv
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[2]
sys.path.insert(0, os.environ.get('BENCHMARK_STYLE_DIR', str(ROOT / 'tools/reports')))
import benchmark_style as bs  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

IVN_FULL = 13.20  # S15P31E109-386 최종 설정, 15편 전체 IVN (초/분)


def main():
    run = json.loads((HERE / 'runs/s1_jobs1/run.json').read_text(encoding='utf-8'))
    with (ROOT / 'Dataset/manifest.csv').open(encoding='utf-8') as f:
        size = {r['oid'].split(':')[1][:12]: f"{r['width']}×{r['height']}" for r in csv.DictReader(f)}
    rows = sorted(((k, 60 * v['feature_s'] / v['duration_s']) for k, v in run['receipts'].items()), key=lambda t: t[1])
    (HERE / 'report/data').mkdir(parents=True, exist_ok=True)
    with (HERE / 'report/data/stage1_cost.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f); w.writerow(['key', 'size', 'duration_s', 'feature_s', 'seconds_per_video_minute'])
        for k, s in rows:
            v = run['receipts'][k]
            w.writerow([k, size.get(k, '1920×1080(시트 원본)'), v['duration_s'], v['feature_s'], round(s, 2)])
    bs.apply()
    fig, ax = plt.subplots(figsize=bs.fig_height(len(rows), per_row=0.22))
    y = list(range(len(rows)))
    ax.barh(y, [s for _, s in rows], color=bs.COLORS['primary'], height=0.6)
    ax.axvline(IVN_FULL, color=bs.COLORS['accent'], lw=1.2, ls='--')
    ax.text(IVN_FULL + 0.2, len(rows) - 0.6, f'IVN 전 구간 {IVN_FULL}', fontsize=7, color=bs.COLORS['accent'])
    ax.set_yticks(y, [f"{k[:6]} · {size.get(k, '시트 원본')}" for k, _ in rows])
    ax.set_xlabel('1단계 처리 시간 (영상 1분당 초, 작업자 1개)')
    ax.set_xlim(0, 17)
    fig.tight_layout()
    (HERE / 'report/figures').mkdir(parents=True, exist_ok=True)
    fig.savefig(HERE / 'report/figures/stage1_cost.svg')
    print(rows)


if __name__ == '__main__':
    main()
