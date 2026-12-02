"""Consolidate every AI100 contextual relabel (pilot20 + until1740 + overnight resume) into one S1 benchmark input.

Read-only over the label sources. Output: data/context_labels.json
Reference boundary = adjacent labeled samples whose (phase/action, object, source, target, occurrence) signature
changes, both sides visible, excluding idle->idle. Represented at the right sample's clip-relative 1fps time.
"""
import glob
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = Path(r'C:\Users\rlead\Desktop\git\robotable_hj_workspace')
AI100 = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-200_ai100'
OLD_FEATURES = WS / 'S15P31E109/experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50/features'
CTX = Path(r'C:\s1w\ctx')  # git-exported pilot20/until1740 JSON (short path: Windows MAX_PATH)
RESUME = WS / 'ai100_contextual_resume_20261027/experiments/boundary_detection/20261027_S15P31E109-193_ai100_contextual_resume/runs'


def read(p):
    return json.loads(Path(p).read_text('utf-8-sig'))


def is_idle(phase):
    p = (phase or '').lower()
    return p in ('', 'none', 'null') or 'idle' in p or 'standby' in p or p in ('static', 'no_action', 'no action')


def boundaries(rows):
    """rows: {sample_index: dict(phase, object, source, target, occ, visible)} -> list of right sample indices."""
    out = []
    for i in sorted(rows):
        if i - 1 not in rows:
            continue
        a, b = rows[i - 1], rows[i]
        if not (a['visible'] and b['visible']):
            continue
        if is_idle(a['phase']) and is_idle(b['phase']):
            continue
        sig = lambda r: (r['phase'], r['object'], r['source'], r['target'], r['occ'])
        if sig(a) != sig(b):
            out.append(i)
    return out


def norm(x):
    return None if x is None else str(x).strip().lower()


def pilot20():
    sel = read(CTX / 'pilot20-v4/selection.json')
    clips = {}
    for o in sel['originals']:
        for c in o['clips']:
            v = read(CTX / 'pilot20-v4/clips' / c['clip_sha256'] / 'descriptive-summary.json')
            rows = {x['sample_index']: dict(phase=norm(x['phase']), object=norm(x['object_appearance']), source=norm(x['source']),
                                            target=norm(x['target']), occ=x['occurrence_id'], visible=x['visibility'] == 'observed')
                    for x in v['observations']}
            clips[c['clip_sha256']] = dict(source='pilot20-v4', original_sha256=c['original_sha256'], rows=rows,
                                           protocol_compliant=bool(v['protocol_compliant']), occurrence_ids=True)
    return clips


def until1740():
    sel = read(CTX / 'until1740-v1/selection.json')
    meta = {c['clip_sha256']: c for o in sel['originals'] for c in o['clips']}
    deviations = set(read(CTX / 'until1740-v1/checkpoint-summary.json')['scope_deviation_clips'])
    clips = {}
    for d in sorted(glob.glob(str(CTX / 'until1740-v1/clips/*'))):
        cid = os.path.basename(d)
        rows = {}
        for f in sorted(glob.glob(d + '/chunks/*/validated.json')):  # earlier chunk core wins over later overlap
            for x in read(f)['observations']:
                rows.setdefault(x['sample_index'], dict(phase=norm(x['phase']), object=norm(x['object_appearance']), source=norm(x['source']),
                                                        target=norm(x['target']), occ=x['occurrence_id'], visible=x['visibility'] == 'observed'))
        if rows:
            clips[cid] = dict(source='until1740-v1', original_sha256=meta[cid]['original_sha256'], rows=rows,
                              protocol_compliant=cid not in deviations, occurrence_ids=True)
    return clips


PRIORITY = [('final-result', 4), ('correction', 3), ('-result', 2), ('attempt-compact', 2)]
SKIP = ('provisional', 'preliminary', 'rejected', 'raw', 'no-result', 'dispatch', 'frames')


def rank(name):
    if any(s in name for s in SKIP):
        return None
    for key, r in PRIORITY:
        if key in name:
            return r
    return None


def samples_of(obj):
    if not isinstance(obj, dict):
        return None
    for k in ('model_response', 'result'):
        if isinstance(obj.get(k), dict) and 'samples' in obj[k]:
            return obj[k]['samples']
    return obj.get('samples')


def resume():
    clips = {}
    for d in sorted(glob.glob(str(RESUME / 'r*'))):
        prog = Path(d) / 'progress.json'
        if not prog.exists():
            continue
        p = read(prog)
        cid = p.get('clip_sha256')
        valid = set(p.get('validated_core_samples') or [])
        if not cid or not valid:
            continue
        best = {}
        for f in glob.glob(d + '/*.json'):
            r = rank(os.path.basename(f))
            if r is None:
                continue
            try:
                s = samples_of(read(f))
            except Exception:
                continue
            for row in s or []:
                if not isinstance(row, list) or not row or row[0] not in valid:
                    continue
                key = (r, os.path.getmtime(f))
                if row[0] not in best or key > best[row[0]][0]:
                    best[row[0]] = (key, row)
        rows = {}
        for i, (_, row) in best.items():
            stage, action, obj = row[1], row[2], row[3]
            target = row[4] if len(row) >= 6 else None
            rows[i] = dict(phase=norm(action), object=norm(obj), source=None, target=norm(target), occ=None, visible=True)
        clips[cid] = dict(source='resume:' + os.path.basename(d), original_sha256=p.get('original_sha256'), rows=rows,
                          protocol_compliant=True, occurrence_ids=False, status=p.get('status'))
    return clips


def main():
    audit = {c['clip_sha256']: c for c in read(AI100 / 'runs/input_audit_v1/clips.json')}
    merged = {}
    for part in (pilot20(), until1740(), resume()):
        for cid, c in part.items():
            assert cid not in merged, f'duplicate clip {cid} in {c["source"]} and {merged[cid]["source"]}'
            merged[cid] = c
    out = []
    for cid, c in merged.items():
        a = audit.get(cid)
        assert a, f'clip {cid} not in AI100'
        orig = c['original_sha256'] or a['original_sha256']
        assert orig == a['original_sha256']
        feat = AI100 / 'features' / f'{cid}.npz'
        if not feat.exists():
            feat = OLD_FEATURES / f'{cid}.npz'
        idx = sorted(c['rows'])
        b = boundaries(c['rows'])
        out.append(dict(clip_sha256=cid, original_sha256=orig, source=c['source'], source_key=a['source_key'],
                        duration_s=a['duration_s'], labeled_samples=idx, n_labeled=len(idx),
                        boundary_samples=b, protocol_compliant=c['protocol_compliant'], occurrence_ids=c['occurrence_ids'],
                        feature_npz=str(feat.relative_to(WS)).replace('\\', '/'), feature_present=feat.exists(),
                        status=c.get('status'),
                        phases=[c['rows'][i]['phase'] for i in idx]))
    out.sort(key=lambda x: (x['source'], x['clip_sha256']))
    body = dict(definition=__doc__.strip(), clips=out, human_reviewed=False,
                totals=dict(clips=len(out), originals=len({x['original_sha256'] for x in out}),
                            labeled_samples=sum(x['n_labeled'] for x in out), boundaries=sum(len(x['boundary_samples']) for x in out)))
    (HERE / 'data').mkdir(exist_ok=True)
    data = json.dumps(body, ensure_ascii=False, indent=1).encode('utf8')
    (HERE / 'data/context_labels.json').write_bytes(data)
    print(json.dumps(body['totals']), hashlib.sha256(data).hexdigest()[:12])
    for src in sorted({x['source'].split(':')[0] for x in out}):
        xs = [x for x in out if x['source'].startswith(src)]
        print(src, len(xs), 'clips', len({x['original_sha256'] for x in xs}), 'orig', sum(x['n_labeled'] for x in xs), 'samples',
              sum(len(x['boundary_samples']) for x in xs), 'bnd', 'missing_feat', sum(not x['feature_present'] for x in xs))


if __name__ == '__main__':
    main()
