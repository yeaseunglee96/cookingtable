"""Two-purpose S1 references from the same AI context relabels (read-only over the labels, no model calls).

Track A (cooking step): a boundary where the cooking action changes, or cooking starts/ends.
  R3  label_audit.py rule (cook keeps its name, manip / aux / idle each collapse to their class, 1 s blips absorbed).
      Transitions between non-cook classes (manip -> idle ...) stay boundaries; kept for comparison with Task193.
  R4  cook keeps its name, every non-cook second collapses into one 'non_cook' label, 1 s blips absorbed.
      Only cook changes / cook start / cook end remain. Frozen as the Track A primary reference.
Track B (hand action): R0, the current dense signature rule (data/context_labels.json of the s1_context_f1 experiment).

Repetition: under R4, every cook run whose action already ran earlier in the same clip is a recurrence.
The recurrence start (and the matching end of the previous run) is scored separately in eval_v2.py.
Output: data/context_labels_R4.json (bench.py input format), data/cook_runs.json
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))

import build_dataset as bd  # noqa: E402
import label_audit as la  # noqa: E402


def seq_labels(rows, vocab, kind):
    """{i: label tuple} per labeled second for R3 / R4, after 1 s blip absorption."""
    lab = {}
    for i, r in rows.items():
        a = la.stem(r['phase'] or 'none', vocab)
        c = la.cls(a)
        if c == 'cook':
            lab[i] = (a,)
        elif kind == 'R4':
            lab[i] = ('non_cook',)
        else:
            lab[i] = ('idle',) if c == 'idle' else (c,)
    seq = la.runs_of(sorted(lab.items()))
    for k in range(1, len(seq) - 1):
        if seq[k][0] == seq[k][1] and seq[k - 1][1] == seq[k][0] - 1 and seq[k + 1][0] == seq[k][1] + 1:
            lab[seq[k][0]] = lab[seq[k][0] - 1]
    return lab


def boundaries(rows, lab, idle_label):
    out = []
    for i in sorted(rows):
        if i - 1 not in rows or not (rows[i - 1]['visible'] and rows[i]['visible']):
            continue
        if lab[i - 1] == idle_label and lab[i] == idle_label:
            continue
        if lab[i - 1] != lab[i]:
            out.append(i)
    return out


def main():
    raw = {}
    for part in (bd.pilot20(), bd.until1740(), bd.resume()):
        raw.update(part)
    base = json.loads((PREV / 'data/context_labels.json').read_text(encoding='utf-8'))
    vocab = {re.sub(r'[\s\-]+', '_', (r['phase'] or 'none')) for c in raw.values() for r in c['rows'].values()}
    clips, runs = [], {}
    for c in base['clips']:
        rows = raw[c['clip_sha256']]['rows']
        lab4 = seq_labels(rows, vocab, 'R4')
        # R3 here must reproduce label_audit.py exactly (checked below)
        assert boundaries(rows, seq_labels(rows, vocab, 'R3'), ('idle',)) == la.variant_boundaries(rows, vocab, 'R3')
        # r4_cook: per labeled sample (aligned with labeled_samples), 1 = cooking action after blip absorption
        clips.append(dict(c, boundary_samples=boundaries(rows, lab4, ('non_cook',)),
                          r4_cook=[int(lab4[i][0] != 'non_cook') for i in c['labeled_samples']]))
        cr, seen = [], set()
        for s, e, v in la.runs_of(sorted(lab4.items())):
            if v[0] == 'non_cook':
                continue
            cr.append(dict(start=s, end=e, action=v[0], recurrence=v[0] in seen))
            seen.add(v[0])
        runs[c['clip_sha256']] = cr
    n = sum(len(c['boundary_samples']) for c in clips)
    out = dict(base, definition='R4 of s1_eval_v2/rules.py: cook action changes / cook start / cook end only; every non-cook '
               'second is one label; 1 s blips absorbed. Same clips, visibility and labeled samples as R0.\n' + base['definition'],
               clips=clips, totals=dict(base['totals'], boundaries=n), human_reviewed=False)
    (HERE / 'data').mkdir(exist_ok=True)
    (HERE / 'data/context_labels_R4.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    (HERE / 'data/cook_runs.json').write_text(json.dumps(dict(rule='R4', human_reviewed=False, clips=runs), ensure_ascii=False, indent=1),
                                             encoding='utf-8')
    rec = sum(r['recurrence'] for v in runs.values() for r in v)
    print('R4 boundaries', n, '| cook runs', sum(len(v) for v in runs.values()), '| recurrences', rec)


if __name__ == '__main__':
    main()
