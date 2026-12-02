"""Figure 1 and the stage table of README.md, from runs/*/receipts.json and run_protocol.json (no model calls).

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

RUNS = [('a1_base', '기준(원래 코드)'), ('a2_gpuprep', 'GPU 전처리'), ('a3_sdpa', 'SDPA'), ('a4_sdpa_prep', 'SDPA + GPU 전처리'),
        ('a5_batch8', '+ 배치 8'), ('a6_batch16', '+ 배치 16'), ('a7_nvdec', '+ NVDEC'), ('a8_pipeline', '+ NVDEC + 파이프라인'),
        ('a9_pipeline_sw', '+ 파이프라인'), ('a10_cudnn', '+ 파이프라인 + cuDNN')]
STAGES = [('decode_wait_s', '디코딩 대기'), ('prep_s', 'CPU·GPU 전처리'), ('h2d_s', 'GPU 전송'), ('forward_s', '모델 계산'), ('other', '기타')]


def rows():
    out = []
    for run, name in RUNS:
        rec = json.loads((HERE / 'runs' / run / 'receipts.json').read_text(encoding='utf-8'))
        proto = json.loads((HERE / 'runs' / run / 'run_protocol.json').read_text(encoding='utf-8'))
        secs = sum(v['seconds_1fps'] for v in rec.values())
        per = {k: 60 * sum(v[k] for v in rec.values()) / secs for k, _ in STAGES[:-1]}
        per['other'] = 60 * sum(v['video_total_s'] for v in rec.values()) / secs - sum(per.values())
        out.append(dict(run=run, name=name, loop_s_per_min=proto['seconds_per_video_minute'],
                        peak_vram_gib=max(v['peak_vram_gib'] for v in rec.values()), **{k: round(v, 2) for k, v in per.items()}))
    return out


def main():
    data = rows()
    (HERE / 'report/data').mkdir(parents=True, exist_ok=True)
    with (HERE / 'report/data/stage_times.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
    bs.apply()
    fig, ax = plt.subplots(figsize=bs.fig_height(len(data), per_row=0.3))
    colors = ['#d9822b', '#3a6ea5', '#8a5a9e', bs.COLORS['primary'], bs.COLORS['baseline']]
    y = list(range(len(data)))[::-1]
    left = [0.0] * len(data)
    for (key, label), color in zip(STAGES, colors):
        vals = [max(r[key], 0) for r in data]
        ax.barh(y, vals, left=left, color=color, label=label, height=0.62)
        left = [a + b for a, b in zip(left, vals)]
    for yy, r in zip(y, data):
        ax.text(r['loop_s_per_min'] + 0.3, yy, f"{r['loop_s_per_min']:.1f}", va='center', fontsize=7)
    ax.set_yticks(y, [r['name'] for r in data])
    ax.set_xlabel('처리 시간 (영상 1분당 초, 3편 합계 기준)')
    ax.set_xlim(0, max(r['loop_s_per_min'] for r in data) * 1.12)
    ax.legend(ncols=5, fontsize=7, loc='upper center', bbox_to_anchor=(0.45, -0.18), frameon=False)
    fig.tight_layout()
    (HERE / 'report/figures').mkdir(parents=True, exist_ok=True)
    fig.savefig(HERE / 'report/figures/stage_times.svg')
    for r in data:
        print(r)


if __name__ == '__main__':
    main()
