"""Label-rule audit: is the dense context reference made of cooking actions, and is the S1 precision real?

Questions (read-only over labels and frozen run outputs; no model calls):
  1. Vocabulary: what do the 1 Hz context labels name? Each action is normalised (slicing -> slice) and put in one class:
     cook (changes the food / is a recipe step), manip (reach, grasp, lift, place ... hand transport), aux (wipe, inspect,
     present ...), idle.
  2. Rule variants: how many boundaries survive coarser rules?
       R0 current signature (action, object, source, target, occurrence)
       R1 normalised action only
       R2 cook step: cook actions keep their name, manip/aux/idle collapse to their class
       R3 R2 with 1 s blips absorbed into the previous segment
  3. Density null: the reference is dense, so a random point is often within +-k s of some boundary. Each method is
     compared with random points placed at the same count per clip on the same labeled positions (lift = P / P_random).
  4. Old coarse labels (AI100 recipe-stage-events, the reference the frozen S1 was scored on): same lift test there.
Output: runs/label_audit.json
"""
import collections
import json
import re
from pathlib import Path

import numpy as np

import build_dataset as bd
from bench import match, read, prf, NATIVE

HERE = Path(__file__).resolve().parent
TOLS = (0, 1, 3)
REPS = 200

COOK = ('cut', 'slice', 'chop', 'mince', 'dice', 'julienne', 'trim', 'peel', 'tear', 'crush', 'grate', 'shred', 'mash', 'smash',
        'mix', 'stir', 'whisk', 'beat', 'knead', 'fold', 'toss', 'fry', 'saute', 'grill', 'heat', 'simmer', 'boil', 'cook', 'roast',
        'bake', 'sear', 'pour', 'add', 'sprinkle', 'season', 'spread', 'sauce', 'coat', 'dip', 'marinate', 'fill', 'stuff', 'roll',
        'wrap', 'flip', 'press', 'squeeze', 'scoop', 'ladle', 'scale', 'scrape', 'wash', 'rinse', 'drain', 'strain', 'blend',
        'measure', 'weigh', 'plate', 'garnish', 'serve', 'transfer', 'score', 'butterfly', 'fillet', 'debone', 'skewer', 'brush',
        'baste', 'shape', 'portion', 'divide', 'split', 'halve', 'core', 'seed', 'pound', 'tenderize', 'flatten', 'crack', 'break',
        'open_package', 'unwrap', 'soak', 'steam', 'melt', 'dissolve', 'dress', 'grind', 'zest', 'juice', 'shell', 'devein', 'gut',
        'carve', 'saw', 'hack', 'chiffonade', 'batonnet', 'brunoise', 'cube', 'separate', 'pinch', 'flick', 'drizzle', 'dust',
        'mold', 'form', 'stack', 'layer', 'arrange', 'assemble', 'top', 'insert', 'thread', 'tie', 'turn_over', 'baste', 'season')
MANIP = ('reach', 'grasp', 'grip', 'regrip', 'lift', 'move', 'transport', 'carry', 'place', 'put', 'set', 'release', 'withdraw',
         'hold', 'position', 'pick', 'retrieve', 'handle', 'adjust', 'touch', 'gather', 'push', 'pull', 'open', 'close', 'take',
         'return', 'reposition', 'slide', 'rotate', 'turn', 'align', 'steady', 'lower', 'raise', 'shift', 'swap', 'switch', 'drop',
         'grab', 'tilt', 'shake', 'tap', 'remove', 'bring', 'hand', 'loaded', 'approach', 'contact', 'stabilize', 'support', 'collect')
AUX = ('wipe', 'clean', 'inspect', 'present', 'point', 'gesture', 'wait', 'rest', 'look', 'show', 'display', 'demonstrate', 'check',
       'examine', 'observe', 'pause', 'dry', 'talk', 'explain', 'count', 'sharpen', 'hone', 'taste', 'smell')


def stem(a, vocab):
    a = re.sub(r'[\s\-]+', '_', a.strip().lower())
    if a.endswith('ing') and len(a) > 5:
        s = a[:-3]
        for c in (s, s + 'e', s[:-1] if len(s) > 2 and s[-1] == s[-2] else None):
            if c and c in vocab:
                return c
        return s
    return a


def cls(a):
    if bd.is_idle(a):
        return 'idle'
    toks = a.split('_')
    for name, keys in (('cook', COOK), ('manip', MANIP), ('aux', AUX)):
        for k in keys:
            if a == k or a.startswith(k) or any(t.startswith(k) for t in toks):
                return name
    return 'other'


def runs_of(seq):
    out = []
    for i, v in seq:
        if out and out[-1][2] == v and out[-1][1] == i - 1:
            out[-1][1] = i
        else:
            out.append([i, i, v])
    return out


def variant_boundaries(rows, vocab, kind):
    """rows: {i: dict(phase, object, ...)} -> right sample indices where the variant label changes (same visibility rule)."""
    if kind == 'R0':
        return bd.boundaries(rows)
    lab = {}
    for i, r in rows.items():
        a = stem(r['phase'] or 'none', vocab)
        c = cls(a)
        lab[i] = ('idle',) if c == 'idle' else (a,) if kind == 'R1' or c == 'cook' else (c,)
    if kind == 'R3':  # absorb 1 s blips into the previous segment
        seq = runs_of(sorted(lab.items()))
        for k in range(1, len(seq) - 1):
            if seq[k][0] == seq[k][1] and seq[k - 1][1] == seq[k][0] - 1 and seq[k + 1][0] == seq[k][1] + 1:
                lab[seq[k][0]] = lab[seq[k][0] - 1]
    out = []
    for i in sorted(rows):
        if i - 1 not in rows or not (rows[i - 1]['visible'] and rows[i]['visible']):
            continue
        if lab[i - 1] == ('idle',) and lab[i] == ('idle',):
            continue
        if lab[i - 1] != lab[i]:
            out.append(i)
    return out


def evaluate(clips, preds, refs):
    out = {}
    for t in TOLS:
        tp = n = m = 0
        for c in clips:
            p, r = preds.get(c, []), refs[c]
            tp += match(p, r, t); n += len(p); m += len(r)
        out[t] = prf(tp, n, m)
    return out


def random_null(clips, cand, counts, refs, rng):
    """Mean precision / F1 of uniformly random points (same count per clip, same candidate positions)."""
    acc = {t: [] for t in TOLS}
    for _ in range(REPS):
        preds = {c: sorted(rng.choice(cand[c], min(counts[c], len(cand[c])), replace=False).tolist()) for c in clips}
        for t, v in evaluate(clips, preds, refs).items():
            acc[t].append((v['precision'], v['f1']))
    return {t: dict(precision=float(np.mean([a for a, _ in v])), f1=float(np.mean([b for _, b in v])),
                    precision_p95=float(np.percentile([a for a, _ in v], 95))) for t, v in acc.items()}


def main():
    raw = {}
    for part in (bd.pilot20(), bd.until1740(), bd.resume()):
        raw.update(part)
    labels = {c['clip_sha256']: c for c in read(HERE / 'data/context_labels.json')['clips']}
    bad = {c['original_sha256'] for c in labels.values() if not c['protocol_compliant']}
    clips = sorted(c for c in labels if labels[c]['original_sha256'] not in bad)
    vocab = {re.sub(r'[\s\-]+', '_', (r['phase'] or 'none')) for c in raw.values() for r in c['rows'].values()}

    # 1. vocabulary
    act = collections.Counter()
    for c in clips:
        for r in raw[c]['rows'].values():
            act[stem(r['phase'] or 'none', vocab)] += 1
    by_cls = collections.Counter()
    for a, n in act.items():
        by_cls[cls(a)] += n
    raw_names = len({r['phase'] for c in clips for r in raw[c]['rows'].values()})

    # 2. variants + R0 boundary composition
    cand = {}
    for c in clips:
        lab = set(labels[c]['labeled_samples'])
        cand[c] = np.array(sorted(i for i in lab if i > 0 and i - 1 in lab))
    seconds = sum(len(v) for v in cand.values())
    refs = {k: {c: [float(i) for i in variant_boundaries(raw[c]['rows'], vocab, k)] for c in clips} for k in ('R0', 'R1', 'R2', 'R3')}
    assert all(refs['R0'][c] == [float(i) for i in labels[c]['boundary_samples']] for c in clips)
    trans = collections.Counter()
    for c in clips:
        rows = raw[c]['rows']
        for i in refs['R0'][c]:
            a, b = (cls(stem(rows[int(i) + d]['phase'] or 'none', vocab)) for d in (-1, 0))
            trans['->'.join(sorted((a, b)))] += 1
    # 1 s blips in R1 (A B A with B one sample long)
    blips = 0
    for c in clips:
        seq = runs_of(sorted((i, stem(r['phase'] or 'none', vocab)) for i, r in raw[c]['rows'].items()))
        blips += sum(1 for k in range(1, len(seq) - 1) if seq[k][0] == seq[k][1] and seq[k - 1][2] == seq[k + 1][2])

    # 3. methods
    runs = {f: read(HERE / f'runs/{f}.json')['methods'] for f in ('v1_baselines', 'v4_motion', 'v7_p90')}
    methods = {'B0_frozen': runs['v1_baselines']['B0_frozen_native_union']['predictions'],
               'B1_grid2s': runs['v1_baselines']['B1_uniform_grid']['predictions'],
               'S5_A': runs['v4_motion']['S5_hgb_pca_motion']['predictions'],
               'S5p90_B': runs['v7_p90']['S5p90_hgb_motion_precision90']['predictions']}
    # 4. old coarse reference on the same clips / labeled positions
    nat = {x['id']: x for x in read(NATIVE)}
    refs['OLD'] = {}
    for c in clips:
        cs = set(cand[c].tolist())
        old = nat[c]['references'] if c in nat else []
        old = eval(old) if isinstance(old, str) else old
        refs['OLD'][c] = sorted({float(round(t)) for t in old if round(t) in cs})
    rng = np.random.default_rng(20261028)
    table = {}
    for rk, rv in refs.items():
        n_ref = sum(len(v) for v in rv.values())
        row = dict(references=n_ref, per_min=n_ref / seconds * 60, methods={})
        for mk, mv in methods.items():
            mv = {c: mv.get(c, []) for c in clips}
            got = evaluate(clips, mv, rv)
            null = random_null(clips, cand, {c: len(mv[c]) for c in clips}, rv, rng)
            row['methods'][mk] = {t: dict(**got[t], random_precision=null[t]['precision'], random_f1=null[t]['f1'],
                                          random_precision_p95=null[t]['precision_p95'],
                                          lift=got[t]['precision'] / null[t]['precision'] if null[t]['precision'] else None)
                                  for t in TOLS}
            row['methods'][mk]['n_pred'] = sum(len(v) for v in mv.values())
        table[rk] = row
    # how much of the old reference is inside the dense one
    cover = {}
    for t in (0, 1):
        tp = sum(match(refs['OLD'][c], refs['R0'][c], t) for c in clips)
        cover[t] = tp / max(1, sum(len(v) for v in refs['OLD'].values()))
    body = dict(clips=len(clips), labeled_seconds=seconds, raw_action_names=raw_names, normalised_action_names=len(act),
                samples_by_class=dict(by_cls), top_actions=act.most_common(40),
                other_actions=[(a, n) for a, n in act.most_common() if cls(a) == 'other'][:40],
                r0_boundary_class_pairs=dict(trans.most_common()), r1_one_second_blips=blips,
                old_refs_matched_by_R0=cover, variants=table, random_reps=REPS, model_api_calls=0)
    full = read(HERE / 'data/context_labels.json')
    for rk in ('R2', 'R3'):  # same clips / visibility, only the boundary rule differs (input for S1_LABELS reruns)
        all_ids = [c['clip_sha256'] for c in full['clips']]
        b = {c: variant_boundaries(raw[c]['rows'], vocab, rk) for c in all_ids}
        v = dict(full, definition=f'{rk} of label_audit.py over ' + full['definition'],
                 clips=[dict(c, boundary_samples=b[c['clip_sha256']]) for c in full['clips']])
        v['totals'] = dict(full['totals'], boundaries=sum(map(len, b.values())))
        (HERE / f'data/context_labels_{rk}.json').write_text(json.dumps(v, ensure_ascii=False, indent=1), 'utf8')
    (HERE / 'runs/label_audit.json').write_text(json.dumps(body, ensure_ascii=False, indent=1), 'utf8')
    print('names raw/normalised', raw_names, len(act), 'samples by class', dict(by_cls), 'blips', blips)
    print('R0 class pairs', dict(trans.most_common(10)))
    print('other', body['other_actions'][:25])
    print('old refs inside R0 (0s/1s)', cover)
    for rk, row in table.items():
        print(f"\n{rk}: refs {row['references']} ({row['per_min']:.1f}/min)")
        for mk, m in row['methods'].items():
            print(f"  {mk:10s} n={m['n_pred']:5d} " + '  '.join(
                f"±{t}: P {m[t]['precision']:.3f} (rand {m[t]['random_precision']:.3f}, lift {m[t]['lift']:.2f}) R {m[t]['recall']:.3f} F1 {m[t]['f1']:.3f} (rand {m[t]['random_f1']:.3f})"
                for t in (1, 3)))


if __name__ == '__main__':
    main()
