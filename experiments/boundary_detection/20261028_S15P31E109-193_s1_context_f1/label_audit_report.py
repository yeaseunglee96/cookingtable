"""Label-rule audit, part 2: which boundary kinds the models hit, and the S5 rerun on coarser rules vs a random null.

Inputs: data/context_labels*.json (label_audit.py), runs/v1_baselines, v4_motion, v7_p90 (R0) and v13_rule_R2/R3
(`S1_LABELS=context_labels_R2.json python bench.py ...`). No fitting here. Output: runs/label_audit_report.json and
report/figures/rule_boundary_kinds.svg, rule_vs_random.svg.
"""
import collections
import json
import re

import numpy as np

import build_dataset as bd
import label_audit as la
from bench import read
from report import BLUE, GRAY, INK2, FIG, HERE, plt, style

KINDS = ('cook->cook', 'cook<->other', 'manip->manip', 'manip/idle/aux')
KIND_LABEL = {'cook->cook': '조리→조리\n(slice→stir 등)', 'cook<->other': '조리 시작·끝\n(position→slice 등)',
              'manip->manip': '손 이동끼리\n(reach→grasp 등)', 'manip/idle/aux': '손 이동·대기·정리'}
RULES = {'R0': ('v4_motion', 'context_labels.json'), 'R2': ('v13_rule_R2', 'context_labels_R2.json'),
         'R3': ('v13_rule_R3', 'context_labels_R3.json')}
RULE_LABEL = {'R0': '현재 규칙 R0', 'R2': '조리 단계 R2', 'R3': '조리 단계 R3\n(1초 깜빡임 흡수)'}


def kind(a, b):
    s = {a, b}
    if s == {'cook'}:
        return 'cook->cook'
    if 'cook' in s:
        return 'cook<->other'
    return 'manip->manip' if s == {'manip'} else 'manip/idle/aux'


def cohort(labels_file):
    d = read(HERE / 'data' / labels_file)
    bad = {c['original_sha256'] for c in d['clips'] if not c['protocol_compliant']}
    clips = [c for c in d['clips'] if c['original_sha256'] not in bad]
    refs = {c['clip_sha256']: [float(i) for i in c['boundary_samples']] for c in clips}
    cand = {}
    for c in clips:
        lab = set(c['labeled_samples'])
        cand[c['clip_sha256']] = np.array(sorted(i for i in lab if i > 0 and i - 1 in lab))
    return refs, cand, sum(len(v) for v in cand.values())


def main():
    rng = np.random.default_rng(20261028)
    raw = {}
    for part in (bd.pilot20(), bd.until1740(), bd.resume()):
        raw.update(part)
    vocab = {re.sub(r'[\s\-]+', '_', (r['phase'] or 'none')) for c in raw.values() for r in c['rows'].values()}
    refs, cand, seconds = cohort('context_labels.json')
    ids = sorted(refs)

    # boundary kinds of the current rule, and how often each method lands within +-1 s of each kind (vs random)
    kinds = {}
    for c in ids:
        rows = raw[c]['rows']
        for i in refs[c]:
            a, b = (la.cls(la.stem(rows[int(i) + d]['phase'] or 'none', vocab)) for d in (-1, 0))
            kinds[(c, i)] = kind(a, b)
    counts = collections.Counter(kinds.values())

    def near(preds):
        hit = collections.Counter()
        for (c, i), k in kinds.items():
            hit[k] += any(abs(p - i) <= 1 for p in preds.get(c, []))
        return {k: hit[k] / counts[k] for k in KINDS}
    r0 = {'B0_frozen': read(HERE / 'runs/v1_baselines.json')['methods']['B0_frozen_native_union']['predictions'],
          'S5p90_B': read(HERE / 'runs/v7_p90.json')['methods']['S5p90_hgb_motion_precision90']['predictions']}
    by_kind = {}
    for m, pr in r0.items():
        null = [near({c: rng.choice(cand[c], min(len(pr.get(c, [])), len(cand[c])), replace=False).tolist() for c in ids})
                for _ in range(la.REPS)]
        got = near(pr)
        by_kind[m] = {k: dict(hit=got[k], random=float(np.mean([n[k] for n in null]))) for k in KINDS}

    # S5 trained and scored on each rule vs random points at the same count per clip
    rules = {}
    for rk, (tag, lf) in RULES.items():
        rr, rc, _ = cohort(lf)
        rid = sorted(rr)
        ms = read(HERE / f'runs/{tag}.json')['methods']
        out = {}
        for name in ('B0_frozen_native_union', 'B1_uniform_grid', 'S5_hgb_pca_motion'):
            src = ms if name in ms else read(HERE / 'runs/v1_baselines.json')['methods']
            pr = {c: src[name]['predictions'].get(c, []) for c in rid}
            got = la.evaluate(rid, pr, rr)
            null = la.random_null(rid, rc, {c: len(pr[c]) for c in rid}, rr, rng)
            out[name] = {t: dict(f1=got[t]['f1'], precision=got[t]['precision'], recall=got[t]['recall'],
                                 random_f1=null[t]['f1'], random_precision=null[t]['precision']) for t in la.TOLS}
            out[name]['n_pred'] = sum(map(len, pr.values()))
        rules[rk] = dict(references=sum(map(len, rr.values())), per_min=sum(map(len, rr.values())) / seconds * 60,
                         methods=out)
    body = dict(boundary_kind_counts={k: counts[k] for k in KINDS}, near_1s_by_kind=by_kind, rules=rules,
                random_reps=la.REPS, model_api_calls=0)
    (HERE / 'runs/label_audit_report.json').write_text(json.dumps(body, ensure_ascii=False, indent=1), 'utf8')

    # figure: what the current reference boundaries are
    fig, ax = plt.subplots(figsize=(9, 2.3))
    total = sum(counts.values())
    left = 0
    for k, col in zip(KINDS, ('#174a8a', '#6fa5e6', GRAY, '#d4d3cf')):
        n = counts[k]
        ax.barh(0, n, left=left, color=col, height=0.55, edgecolor='#fcfcfb', linewidth=2)
        ax.text(left + n / 2, 0.52, f'{KIND_LABEL[k]}\n{n}개 · {n / total:.0%}', ha='center', va='bottom', fontsize=8.5, color=INK2)
        left += n
    ax.set_xlim(0, total)
    ax.set_ylim(-0.4, 1.6)
    ax.axis('off')
    ax.set_title(f'현재 정답 경계 {total:,}개의 종류 (34원본)', loc='left', fontsize=10.5, color=INK2)
    fig.tight_layout()
    fig.savefig(FIG / 'rule_boundary_kinds.svg')

    # figure: retrained S5 vs random points at the same count, per rule
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    x = np.arange(len(RULES))
    for ax, t in zip(axes, (1, 3)):
        m = [rules[r]['methods']['S5_hgb_pca_motion'][t]['f1'] for r in RULES]
        n = [rules[r]['methods']['S5_hgb_pca_motion'][t]['random_f1'] for r in RULES]
        ax.bar(x - 0.19, m, 0.36, color=BLUE, label='S5 (해당 규칙으로 재학습)', zorder=2)
        ax.bar(x + 0.19, n, 0.36, color=GRAY, label='같은 개수 무작위', zorder=2)
        for xi, a, b in zip(x, m, n):
            ax.text(xi - 0.19, a + 0.01, f'{a:.2f}', ha='center', fontsize=8, color=INK2)
            ax.text(xi + 0.19, b + 0.01, f'{b:.2f}', ha='center', fontsize=8, color=INK2)
            ax.text(xi, max(a, b) + 0.07, f'차이 +{a - b:.2f}', ha='center', fontsize=8.5, color=INK2, fontweight='bold')
        ax.set_xticks(x, [f"{RULE_LABEL[r]}\n{rules[r]['per_min']:.1f}개/분" for r in RULES], fontsize=8)
        ax.set_title(f'F1 ±{t}초', loc='left', fontsize=10, color=INK2)
        ax.set_ylim(0, 0.95)
        style(ax)
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, fontsize=8.5, loc='upper right', ncol=2)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(FIG / 'rule_vs_random.svg')

    print(json.dumps(dict(counts=body['boundary_kind_counts'], by_kind=by_kind), ensure_ascii=False, indent=1))
    for rk, row in rules.items():
        print(rk, f"{row['per_min']:.1f}/min", {n: {t: f"{v[t]['f1']:.3f}/{v[t]['random_f1']:.3f}" for t in (0, 1, 3)}
                                                 for n, v in row['methods'].items()})


if __name__ == '__main__':
    main()
