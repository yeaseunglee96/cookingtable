"""Validate the shared video catalog and three-column human label CSV files."""
import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path
ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
HEADER = ['start_s', 'end_s', 'label']
def validate_labels(path, duration):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != HEADER: raise ValueError(f'{path}: expected {HEADER}')
        end = 0.0
        count = 0
        for number, row in enumerate(reader, 2):
            if None in row or any(row.get(k) is None for k in HEADER): raise ValueError(f'{path}:{number}: wrong columns')
            a, b = float(row['start_s']), float(row['end_s'])
            if not all(map(math.isfinite, (a, b))) or not 0 <= a < b <= duration + .001 or a < end - .00001:
                raise ValueError(f'{path}:{number}: invalid or overlapping time')
            end = b
            count += 1
        return count
def catalog():
    with (ROOT / 'video/manifest.csv').open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))
def file_hash(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def verify_benchmark(records):
    manifest = ROOT / 'Dataset/manifest.csv'
    if not manifest.exists():
        return {'benchmark_videos': 0, 'benchmark_segments': 0, 'benchmark_oids': set()}
    with manifest.open(encoding='utf-8-sig', newline='') as stream:
        benchmark = list(csv.DictReader(stream))
    registered = {r['oid']: r for r in records}
    seen, segments = set(), 0
    for record in benchmark:
        oid = record['oid']
        if oid in seen or oid not in registered:
            raise ValueError('Invalid/duplicate benchmark OID: ' + oid)
        seen.add(oid)
        for key in ('path', 'dish', 'duration_s', 'width', 'height', 'fps', 'file_size', 'legacy_id', 'parent_oid', 'source_url', 'source_license', 'source_start_s', 'source_end_s', 'collection'):
            if record[key] != registered[oid][key]:
                raise ValueError('Benchmark/catalog mismatch: ' + key)
        video_id = 'sha256-' + oid.split(':')[1][:12]
        # benchmark originals stay in their team folder (video/0. <name>/...) at original_video_path
        if record['video_id'] != video_id or not record['path'].startswith('video/') or record['path'] != record['original_video_path']:
            raise ValueError('Invalid benchmark identity/path')
        for key, hash_key in (('annotation_path', 'annotation_sha256'), ('review_path', 'review_sha256'), ('audit_path', 'audit_sha256')):
            path = (ROOT / record[key]).resolve()
            if not path.is_relative_to((ROOT / 'Dataset/annotations' / video_id).resolve()) or not path.is_file():
                raise ValueError('Invalid benchmark annotation path: ' + str(path))
            if file_hash(path) != record[hash_key]:
                raise ValueError('Changed benchmark annotation/evidence: ' + str(path))
        label = ROOT / record['annotation_path']
        count = validate_labels(label, float(record['duration_s']))
        document = json.loads((ROOT / record['review_path']).read_text(encoding='utf-8-sig'))
        videos = document.get('videos', [])
        if len(videos) != 1 or videos[0].get('sha256') != oid.split(':')[1]:
            raise ValueError('Benchmark review identifies different media')
        annotation = videos[0].get('annotation', {})
        reviewed = annotation.get('segments', [])
        if annotation.get('completed') is not True or not reviewed or not all(s.get('reviewed') is True for s in reviewed):
            raise ValueError('Benchmark contains unreviewed intervals')
        if annotation.get('author') != record['annotator'] or record['annotation_status'] != 'human_reviewed_personal':
            raise ValueError('Invalid benchmark author/status')
        with label.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        if count != int(record['segment_count']) or count != len(reviewed) or any(
            abs(float(row['start_s']) - segment['start_s']) > .0011
            or abs(float(row['end_s']) - segment['end_s']) > .0011
            or row['label'] != segment['label'] or not row['label'].strip()
            for row, segment in zip(rows, reviewed)
        ):
            raise ValueError('Benchmark CSV and review disagree')
        duration = sum(float(r['end_s']) - float(r['start_s']) for r in rows)
        if abs(duration - float(record['annotated_duration_s'])) > .0011:
            raise ValueError('Wrong annotated duration')
        if not record['source_group'] or record['split'] not in ('unassigned', 'train', 'val', 'test'):
            raise ValueError('Invalid source grouping or split')
        segments += count
    # membership is by Dataset/manifest.csv registration, not by folder: originals stay in their team folder
    if seen != {r['oid'] for r in records if r['path'] in {b['path'] for b in benchmark}}:
        raise ValueError('Benchmark and global catalog membership disagree')
    return {'benchmark_videos': len(benchmark), 'benchmark_segments': segments, 'benchmark_oids': seen}


def verify(hash_files=False, strict_archive_labels=False):
    records = catalog()
    seen, prefixes, paths = set(), set(), set()
    labels = pointers = 0
    archive_issues = []
    excluded_manifest = ROOT / 'Dataset/metadata/excluded.csv'
    excluded = {}
    if excluded_manifest.exists():
        with excluded_manifest.open(encoding='utf-8-sig', newline='') as stream:
            excluded = {r['oid']: r for r in csv.DictReader(stream)}
    for record in records:
        oid = record['oid']
        if not re.fullmatch(r'sha256:[a-f0-9]{64}', oid) or oid in seen: raise ValueError('Invalid/duplicate OID: ' + oid)
        sha = oid.split(':', 1)[1]
        if sha[:12] in prefixes: raise ValueError('OID prefix collision: increase filename prefix length')
        seen.add(oid); prefixes.add(sha[:12])
        path = (ROOT / record['path']).resolve()
        if not any(path.is_relative_to((ROOT / folder).resolve()) for folder in ('video', 'Dataset/videos')) or not path.is_file(): raise ValueError('Missing/outside media roots: ' + str(path))
        duration = float(record['duration_s'])
        if not math.isfinite(duration) or duration <= 0: raise ValueError('Invalid duration')
        seconds = math.floor(duration)
        resolutions = {int(record['height']), min(int(record['width']), int(record['height']))}
        stems = {f"{record['dish']}_{resolution}p_{seconds // 60:02d}m{seconds % 60:02d}s_{sha[:12]}" for resolution in resolutions}
        if path.stem not in stems or path.parent.name != path.stem: raise ValueError('Invalid video name: ' + str(path))
        paths.add(path)
        if path.stat().st_size < 1024:
            text = path.read_text(encoding='utf8')
            if 'oid ' + oid not in text or 'size ' + record['file_size'] not in text: raise ValueError('Wrong LFS pointer: ' + str(path))
            pointers += 1
        else:
            if path.stat().st_size != int(record['file_size']): raise ValueError('Wrong size: ' + str(path))
            if hash_files:
                actual = file_hash(path)
                if actual != sha: raise ValueError('Wrong hash: ' + str(path))
        for label in path.parent.glob('labels*.csv'):
            review = label.with_suffix('.json')
            if excluded.get(oid, {}).get('reason') == 'annotation_identity_mismatch' and review.exists():
                document = json.loads(review.read_text(encoding='utf-8-sig'))
                if any(v.get('sha256') != sha for v in document.get('videos', [])):
                    message = str(label.relative_to(ROOT)) + ': annotation_identity_mismatch (retained outside benchmark)'
                    if strict_archive_labels:
                        raise ValueError(message)
                    archive_issues.append(message)
                    continue
            labels += validate_labels(label, duration)
    actual = {p.resolve() for folder in ('video', 'Dataset/videos') for p in (ROOT / folder).rglob('*') if p.suffix.lower() in ('.mp4', '.mov', '.webm', '.avi', '.mkv')}
    if actual != paths: raise ValueError('Unregistered or missing videos')
    benchmark = verify_benchmark(records)
    if excluded_manifest.exists() and (set(excluded) != {r['oid'] for r in records} - benchmark.pop('benchmark_oids', set())):
        raise ValueError('Exclusion inventory and remaining videos disagree')
    return {'videos': len(records), 'lfs_pointers': pointers, 'label_segments': labels + benchmark['benchmark_segments'], 'hash_files': hash_files,
            **benchmark, 'archive_label_issues': archive_issues}
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hash', action='store_true', help='Hash hydrated video bytes, including large files')
    parser.add_argument('--strict-archive-labels', action='store_true', help='Also fail for documented wrong-video label copies retained outside Dataset')
    args = parser.parse_args()
    print(verify(args.hash, args.strict_archive_labels))
