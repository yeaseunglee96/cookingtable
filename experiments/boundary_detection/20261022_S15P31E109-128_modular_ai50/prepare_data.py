"""Freeze selected Git blobs and verified LFS bytes without checking out shared inputs."""
import argparse
import collections
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
COMMIT = 'c19dd00720751f2aae3b950cce6f8ad67b04e1dd'
BASE = 'data/ai_training_100_20261021'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def digest(b):
    return hashlib.sha256(b).hexdigest()


def atomic_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temp, path)


def git_blobs(paths):
    query = ''.join(f'{COMMIT}:{BASE}/{p}\n' for p in paths).encode()
    data = subprocess.run(['git', 'cat-file', '--batch'], cwd=ROOT, input=query,
                          stdout=subprocess.PIPE, check=True).stdout
    pos, out = 0, {}
    for path in paths:
        end = data.index(b'\n', pos)
        header = data[pos:end].split()
        assert len(header) == 3 and header[1] == b'blob', (path, header)
        size = int(header[2])
        out[path] = data[end + 1:end + 1 + size]
        pos = end + size + 2
    assert pos == len(data)
    return out


def select_sources(manifest):
    a, b = 'playlist-cooking-20261021', 'PLhDx3db4BL5DflM1T5tJun_XUg28pEXAz'
    sources = manifest['sources']
    groups = [sorted((s for s in sources if s['source_group'] == a), key=lambda s:s['original_sha256'])[:30],
              [s for s in sources if s['source_group'] == b],
              [s for s in sources if s['source_group'] not in (a, b)]]
    assert [len(g) for g in groups] == [30, 16, 4]
    selected = [dict(s, split=n) for n, group in zip(['train', 'validation', 'test'], groups) for s in group]
    assert len({s['original_sha256'] for s in selected}) == len({s['source_identity'] for s in selected}) == 50
    group_splits = collections.defaultdict(set)
    for s in selected:
        group_splits[s['source_group']].add(s['split'])
    assert len(group_splits) == 6 and all(len(s) == 1 for s in group_splits.values())
    return selected


def validate_labels(clip, mask, labels, project):
    assert digest(labels) == mask['labels_sha256'] and digest(project) == mask['project_sha256']
    rows = list(csv.DictReader(io.StringIO(labels.decode('utf-8-sig'))))
    obj = json.loads(project)
    assert obj['sha256'] == clip['clip_sha256'] and obj['pipeline_complete'] is True
    assert obj['completed'] is False and not obj.get('author')
    segments = obj['segments']
    assert rows and len(rows) == len(segments)
    for i, (row, seg) in enumerate(zip(rows, segments)):
        assert list(row) == ['start_s', 'end_s', 'label']
        a, b = float(row['start_s']), float(row['end_s'])
        assert 0 <= a < b <= clip['duration_s'] + .001 and seg.get('reviewed') is False
        assert abs(a - seg['start_s']) < .001 and abs(b - seg['end_s']) < .001
        assert row['label'] == seg['label'] and row['label'].strip()
        if i:
            assert abs(a - float(rows[i-1]['end_s'])) < .001
    assert abs(float(rows[0]['start_s'])) < .001
    assert abs(float(rows[-1]['end_s']) - clip['duration_s']) < .001
    candidates = [float(r['start_s']) for r in rows[1:]]
    assert len(candidates) == len(mask['boundary_candidates'])
    assert all(abs(t - m['at_s']) < .001 for t, m in zip(candidates, mask['boundary_candidates']))
    unknown = mask['unknown_boundary_intervals_closed_s']
    assert all(0 <= a <= b <= clip['duration_s'] + .001 for a,b in unknown)
    known = [t for t in candidates if not any(a <= t <= b for a,b in unknown)]
    return segments, known


def prepare(fetch=False):
    start = time.perf_counter()
    initial = git_blobs(['manifest.json', 'boundary-supervision.json'])
    manifest = json.loads(initial['manifest.json'])
    masks = {c['clip_sha256']: c for c in json.loads(initial['boundary-supervision.json'])['clips']}
    sources = select_sources(manifest)
    split = {s['original_sha256']: s['split'] for s in sources}
    clips = [dict(c, split=split[c['original_sha256']]) for c in manifest['clips'] if c['original_sha256'] in split]
    assert len(clips) == 65
    assert {c['clip_sha256'] for c in clips} == {i for s in sources for i in s['clips']}
    independent = json.loads((HERE/'coordination/input_selection.json').read_text(encoding='utf-8'))
    assert independent['dataset_commit'] == COMMIT
    assert sources == independent['sources']
    assert {(c['clip_sha256'],c['split']) for c in clips} == {(c['clip_sha256'],c['split']) for c in independent['clips']}
    tree = subprocess.check_output(['git','ls-tree','-r','--name-only',COMMIT,BASE+'/clips'],cwd=ROOT).decode().splitlines()
    selected_dirs = {str(Path(c['video']).parent).replace('\\','/') for c in clips}
    extras = [p[len(BASE)+1:] for p in tree if str(Path(p[len(BASE)+1:]).parent).replace('\\','/') in selected_dirs and not p.endswith('/video.mp4')]
    paths = list(dict.fromkeys([c[k] for c in clips for k in ['video','labels','project']] + extras))
    blobs = git_blobs(paths)
    for p, content in {**initial, **blobs}.items():
        dest = HERE/'data/frozen'/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Store pointers as metadata; media is copied separately only after SHA verification.
        dest.write_bytes(content)
    frozen = dict(schema='modular-ai50-frozen-selection-v1',dataset_commit=COMMIT,sources=sources,clips=clips,
                  source_manifest_sha256=digest(initial['manifest.json']),
                  boundary_supervision_sha256=digest(initial['boundary-supervision.json']),
                  coordinator_selection_sha256=sha(HERE/'coordination/input_selection.json'))
    atomic_json(HERE/'data/selection.json', frozen)
    gitdir = Path(subprocess.check_output(['git','rev-parse','--git-common-dir'],cwd=ROOT).decode().strip())
    if not gitdir.is_absolute():
        gitdir = ROOT/gitdir
    def lfs_path(cid):
        return gitdir/'lfs/objects'/cid[:2]/cid[2:4]/cid
    missing = [c for c in clips if not lfs_path(c['clip_sha256']).exists()]
    if missing:
        assert fetch, 'Selected LFS objects missing; rerun --fetch'
        includes = ','.join(BASE+'/'+c['video'] for c in missing)
        subprocess.run(['git','lfs','fetch','--include='+includes,'--exclude=','origin',COMMIT],cwd=ROOT,check=True)
    videos, media_bytes = [], 0
    for c in clips:
        cid, mask = c['clip_sha256'], masks[c['clip_sha256']]
        pointer = blobs[c['video']].decode('ascii')
        assert 'oid sha256:'+cid in pointer
        expected_size = int(next(l.split()[1] for l in pointer.splitlines() if l.startswith('size ')))
        src = lfs_path(cid)
        assert src.stat().st_size == expected_size and sha(src) == cid, cid
        dest = HERE/'data/media'/f'{cid}.mp4'
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists() or sha(dest) != cid:
            temp = dest.with_suffix('.tmp')
            shutil.copyfile(src,temp)
            os.replace(temp,dest)
        assert sha(dest) == cid
        media_bytes += expected_size
        segments, boundaries = validate_labels(c,mask,blobs[c['labels']],blobs[c['project']])
        provenance = {p:digest(blobs[p]) for p in extras if p.startswith(str(Path(c['video']).parent).replace('\\','/')+'/')}
        videos.append(dict(c, id=cid,source_identity=c['source_key'],feature_path=f'features/{cid}.npz',
                           media_path=f'data/media/{cid}.mp4',boundary_times_s=boundaries,
                           unknown_intervals_closed_s=mask['unknown_boundary_intervals_closed_s'],segments=segments,
                           labels_sha256=digest(blobs[c['labels']]),project_sha256=digest(blobs[c['project']]),
                           boundary_supervision=mask,provenance_blob_hashes=provenance,
                           media_sha256_verified=True,media_size_bytes=expected_size))
    dataset = dict(schema='modular-ai50-v1',dataset_commit=COMMIT,reference_status='unreviewed_ai_only',
                   preparation_status='MEDIA_VERIFIED_FEATURES_PENDING',videos=videos,
                   selection_sha256=sha(HERE/'data/selection.json'),
                   source_manifest_sha256=frozen['source_manifest_sha256'],
                   boundary_supervision_sha256=frozen['boundary_supervision_sha256'],
                   limitations=['Unreviewed AI reference only; no human accuracy claim.',
                                'Train contains one recorded broad group; no strict group OOF.',
                                'Test has four originals in four groups outside training domains.'])
    atomic_json(HERE/'data/dataset.json',dataset)
    receipt = dict(status='MEDIA_VERIFIED_FEATURES_PENDING',originals=50,groups=6,clips=len(videos),
                   duration_s=sum(c['duration_s'] for c in clips),media_bytes=media_bytes,
                   sources_per_split=dict(collections.Counter(s['split'] for s in sources)),
                   clips_per_split=dict(collections.Counter(c['split'] for c in clips)),
                   segments=sum(len(v['segments']) for v in videos),
                   known_boundaries_per_split={s:sum(len(v['boundary_times_s']) for v in videos if v['split']==s) for s in split.values()},
                   fetched_missing_objects=len(missing),elapsed_s=time.perf_counter()-start,
                   dataset_sha256=sha(HERE/'data/dataset.json'),prepare_code_sha256=sha(__file__))
    atomic_json(HERE/'data/preparation_receipt.json',receipt)
    print(json.dumps(receipt,indent=2),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--fetch',action='store_true')
    prepare(parser.parse_args().fetch)
