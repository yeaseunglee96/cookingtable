"""Share vector plots from checked strata tables;PNG is a local rendering preview."""
import csv
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from search import HERE, sha, dump


def main():
    folder = HERE/'diagnostics/20261021_motion_tolerance_selection_strata_v1'
    report = json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
    assert report['status'] == 'numeric_report_complete_plot_review_pending'
    assert all(sha(folder/n) == h for n, h in report['outputs'].items())
    rows = {}
    for name in ['density_summary.csv', 'frequency_summary.csv']:
        with (folder/name).open(encoding='utf-8-sig', newline='') as f:rows[name] = list(csv.DictReader(f))
    svg = folder/'main_density_frequency.svg';preview = folder/'main_density_frequency_svg_source.png'
    assert not svg.exists() and not preview.exists() and not (folder/'svg_export_receipt.json').exists()
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharey='row')
    for col, tolerance in enumerate([1, 3]):
        for selected, offset, color in [(1, -.18, '#3768a8'), (3, .18, '#ce7a2b')]:
            selected_rows = lambda name: [r for r in rows[name] if (r['policy'], int(r['selection_tolerance_s']), int(r['evaluation_tolerance_s'])) == ('main', selected, tolerance)]
            density = selected_rows('density_summary.csv');frequency = selected_rows('frequency_summary.csv')
            assert len(density) == len(frequency) == 3
            axes[0, col].bar(np.arange(3)+offset, [float(r['f1']) for r in density], .34, color=color, label=str(selected)+'s-selected')
            point = np.asarray([float(r['recall']) for r in frequency]);low = np.asarray([float(r['minimum_recall']) for r in frequency]);high = np.asarray([float(r['maximum_recall']) for r in frequency])
            axes[1, col].bar(np.arange(3)+offset, point, .34, color=color, yerr=np.vstack([point-low, high-point]), capsize=4)
        axes[0, col].set_title('Evaluation tolerance: '+str(tolerance)+'s');axes[0, col].set_xticks(range(3), ['<2/min', '2-4/min', '>=4/min'])
        axes[1, col].set_xticks(range(3), ['1 occurrence\n107 boundaries', '2-4 occurrences\n102 boundaries', '>=5 occurrences\n210 boundaries'])
        axes[0, col].legend();axes[0, col].set_xlabel('Human boundary density');axes[1, col].set_xlabel('Exact label-string frequency')
        for ax in axes[:, col]:ax.set_ylim(0, 1);ax.grid(axis='y', alpha=.2);ax.set_axisbelow(True)
    axes[0, 0].set_ylabel('Micro boundary F1');axes[1, 0].set_ylabel('Nominal boundary recall')
    fig.suptitle('Same human splits: separately selected main policies', fontsize=15)
    fig.text(.5, .015, 'Bottom error bars: maximum-matching assignment range,not statistical confidence. Development-exposed32videos/22groups.', ha='center', fontsize=9)
    fig.tight_layout(rect=[0, .035, 1, .95]);fig.savefig(svg);fig.savefig(preview, dpi=150);plt.close(fig)
    dump(folder/'svg_export_receipt.json', dict(status='vector_export_complete_actual_plot_review_pending',
         source_sha256=sha(Path(__file__)), report_receipt_sha256=sha(folder/'receipt.json'),
         inputs={n: sha(folder/n) for n in rows}, vector_output=svg.name, vector_sha256=sha(svg),
         local_preview=preview.name, local_preview_sha256=sha(preview),
         scope='Same checked CSV values in a vector figure and local same-figure PNG preview;not new numerical results.', paid_calls=0))


if __name__ == '__main__':main()
