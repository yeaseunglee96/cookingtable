"""Independent read-only audit of frozen Git input; never edits labeling state."""
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
COMMIT = 'c19dd00720751f2aae3b950cce6f8ad67b04e1dd'
BASE = 'data/ai_training_100_20261021'


def batch_read(paths):
    query = ''.join(f'{COMMIT}:{BASE}/{p}\n' for p in paths).encode()
    result = subprocess.run(['git', 'cat-file', '--batch'], cwd=ROOT,
                            input=query, stdout=subprocess.PIPE, check=True).stdout
    cursor, blobs = 0, {}
    for p in paths:
        end = result.index(b'\n', cursor)
        header = result[cursor:end].split()
        assert len(header) == 3 and header[1] == b'blob', (p, header)
        size = int(header[2])
        blobs[p] = result[end + 1:end + 1 + size]
        cursor = end + 2 + size
    assert cursor == len(result)
    return blobs


def digest(b):
    return hashlib.sha256(b).hexdigest()


def main():
    blobs = batch_read(['manifest.json', 'boundary-supervision.json'])
    manifest = json.loads(blobs['manifest.json'])
    masks = json.loads(blobs['boundary-supervision.json'])
    masks = {c['clip_sha256']: c for c in masks['clips']}
    sources = manifest['sources']
    group_a = 'playlist-cooking-20261021'
    group_b = 'PLhDx3db4BL5DflM1T5tJun_XUg28pEXAz'
    train = sorted([s for s in sources if s['source_group'] == group_a],
                   key=lambda s: s['original_sha256'])[:30]
    val = [s for s in sources if s['source_group'] == group_b]
    test = [s for s in sources if s['source_group'] not in (group_a, group_b)]
    assert (len(train), len(val), len(test)) == (30, 16, 4)
    split = {s['original_sha256']: name for name, group in
             [('train', train), ('validation', val), ('test', test)] for s in group}
    assert len(split) == 50
    selected_sources = train + val + test
    assert len({s['source_identity'] for s in selected_sources}) == 50
    groups = collections.defaultdict(set)
    for s in selected_sources:
        groups[s['source_group']].add(split[s['original_sha256']])
    assert all(len(v) == 1 for v in groups.values())
    clips = [dict(c, split=split[c['original_sha256']]) for c in manifest['clips']
             if c['original_sha256'] in split]
    assert {c['clip_sha256'] for c in clips} == {v for s in selected_sources for v in s['clips']}
    paths = [c[k] for c in clips for k in ['video', 'labels', 'project']]
    content = batch_read(paths)
    counts, reviewed = collections.defaultdict(collections.Counter), collections.Counter()
    audited = []
    for c in clips:
        cid = c['clip_sha256']
        mask = masks[cid]
        labels, project = content[c['labels']], content[c['project']]
        assert digest(labels) == mask['labels_sha256'], cid
        assert digest(project) == mask['project_sha256'], cid
        pointer = content[c['video']].decode('ascii')
        assert 'oid sha256:' + cid in pointer, (cid, pointer)
        rows = list(csv.DictReader(io.StringIO(labels.decode('utf-8-sig'))))
        assert rows and list(rows[0]) == ['start_s', 'end_s', 'label'], cid
        obj = json.loads(project)
        assert obj['sha256'] == cid and obj['pipeline_complete'] is True, cid
        assert obj['completed'] is False and not obj.get('author'), cid
        segments = obj['segments']
        assert len(segments) == len(rows), cid
        for i, (row, seg) in enumerate(zip(rows, segments)):
            start, end = float(row['start_s']), float(row['end_s'])
            assert 0 <= start < end <= c['duration_s'] + .001, (cid, i)
            assert abs(start - seg['start_s']) < .001 and abs(end - seg['end_s']) < .001
            assert row['label'] == seg['label'] and row['label'].strip()
            assert seg.get('reviewed') is False, (cid, i, seg.get('reviewed'))
            reviewed[str(seg.get('reviewed'))] += 1
            if i:
                assert abs(start - float(rows[i - 1]['end_s'])) < .001, (cid, i, 'gap/overlap')
        assert abs(float(rows[0]['start_s'])) < .001
        assert abs(float(rows[-1]['end_s']) - c['duration_s']) < .001
        candidates = [float(r['start_s']) for r in rows[1:]]
        assert len(candidates) == len(mask['boundary_candidates']), cid
        assert all(abs(t - m['at_s']) < .001 for t, m in zip(candidates, mask['boundary_candidates']))
        unknown = mask['unknown_boundary_intervals_closed_s']
        for a, b in unknown:
            assert 0 <= a <= b <= c['duration_s'] + .001, cid
        known = [t for t in candidates if not any(a <= t <= b for a, b in unknown)]
        usable_s = c['duration_s'] - sum(b - a for a, b in unknown)
        assert usable_s > 0, cid
        stat = counts[c['split']]
        stat['clips'] += 1
        stat['duration_s'] += c['duration_s']
        stat['segments'] += len(rows)
        stat['boundary_candidates'] += len(candidates)
        stat['known_ai_boundary_candidates'] += len(known)
        stat['masked_candidates'] += len(candidates) - len(known)
        stat['short_segments_le3s'] += sum(float(r['end_s'])-float(r['start_s']) <= 3 for r in rows)
        audited.append(dict(c, labels_sha256=digest(labels), project_sha256=digest(project),
                            boundary_supervision=mask, known_ai_boundaries_s=known))
    output = dict(schema='modular-ai50-selection-v1', dataset_commit=COMMIT,
                  reference_status='unreviewed_ai_only', source_manifest_sha256=digest(blobs['manifest.json']),
                  boundary_supervision_sha256=digest(blobs['boundary-supervision.json']),
                  sources=[dict(s, split=split[s['original_sha256']]) for s in selected_sources],
                  clips=audited)
    out = HERE / 'input_selection.json'
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    report = dict(dataset_commit=COMMIT, source_count=50, clip_count=len(clips),
                  source_groups={g: next(iter(v)) for g, v in groups.items()},
                  sources_per_split={'train': 30, 'validation': 16, 'test': 4},
                  statistics={k: dict(v) for k, v in counts.items()},
                  reviewed_flags=dict(reviewed), selection_sha256=digest(out.read_bytes()),
                  passed=['50 distinct original SHAs and identities', 'no recorded group overlap',
                          'Git LFS pointers equal expected media SHAs', 'label/project hashes match mask',
                          'AI pipeline_complete true, human completed false, reviewed false preserved',
                          'CSV/project rows agree', 'coverage, positive lengths, no gap/overlap',
                          'boundary candidates match CSV', 'closed unknown intervals retained'],
                  not_yet_checked=['actual LFS media bytes/decode', 'feature cache', 'training/results'])
    (HERE / 'input_audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
