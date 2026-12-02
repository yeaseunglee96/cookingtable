"""Stage wall time per video minute (19.1-min joined input), P-core vs E-core 4-thread runs."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

LABELS = [('a_decode_1fps', '(a) 디코딩·1fps 추출'), ('b_mobilenet576_torch_cpu', '(b) MobileNet 576 (PyTorch)'),
          ('c_kts_6_per_min', '(c) KTS 분당 6개'), ('d1_difference_tcn_verifier', '(d) 차분 TCN + 확인기'),
          ('d2_hgb_predict_synthetic_input', '(d) HGB'), ('e_repetition_rule', '(e) 반복 묶기 규칙')]
COLORS = ['#9aa3a8', '#08715b', '#d9822b', '#3a6ea5', '#8a5a9e', '#242b2f']


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--summary', required=True); ap.add_argument('--font', required=True)
    ap.add_argument('--out', required=True); a = ap.parse_args()
    font_manager.fontManager.addfont(a.font)
    plt.rcParams['font.family'] = font_manager.FontProperties(fname=a.font).get_name()
    plt.rcParams['svg.fonttype'] = 'path'
    s = json.loads(Path(a.summary).read_text(encoding='utf-8'))
    fig, ax = plt.subplots(figsize=(6.3, 2.6))
    names = []
    for row, run in enumerate(s['runs']):
        m = run['media']['joined_3videos.720p30.mp4']
        left = 0.
        for (key, label), color in zip(LABELS, COLORS):
            v = m['stages'][key]['wall_s'] / m['duration_min']
            ax.barh(row, v, left=left, color=color, label=label if row == 0 else None)
            left += v
        ax.text(left + .03, row, f'{left:.2f}초', va='center', fontsize=9)
        names.append('P코어 4스레드 (논리 0-3)' if run['affinity'][0] == 0 else 'E코어 4개 (논리 12-15)')
    ax.set_yticks(range(len(names)), names, fontsize=9)
    ax.set_xlabel('영상 1분당 처리 시간 (초, wall, 3회 중앙값)', fontsize=9)
    ax.set_xlim(0, 4.2); ax.invert_yaxis(); ax.grid(axis='x', alpha=.3)
    ax.legend(fontsize=7, ncol=3, loc='upper center', bbox_to_anchor=(.5, -.38), frameon=False)
    fig.tight_layout()
    fig.savefig(a.out)


if __name__ == '__main__':
    main()
