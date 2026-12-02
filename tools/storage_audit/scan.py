"""Read-only Git LFS inventory; generate an offline, deployable storage dashboard.

Only the explicitly chosen output directory is written. No fetch, prune, checkout,
history rewrite, model call, DB connection or repository configuration change.
Python 3.10+ and Git LFS; no third-party Python packages required.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import uuid
import zipfile

HERE = Path(__file__).resolve().parent
VIDEO = {'.mp4', '.mov', '.webm', '.mkv', '.avi'}
IMAGE = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}
CATEGORIES = {
    'video': {'name': '원본·파생 영상', 'color': '#e6d9bc', 'destination': '미디어 저장소'},
    'research': {'name': '연구 압축자료', 'color': '#bdb2ec', 'destination': '연구 보관소'},
    'frames': {'name': '분석 프레임', 'color': '#b8d7c9', 'destination': '작업 캐시'},
    'images': {'name': '이미지·도표', 'color': '#b8d0ec', 'destination': '용도별 분리'},
    'features': {'name': '실험 특징 배열', 'color': '#d8c8e8', 'destination': '연구 보관소'},
    'backup': {'name': 'DB 백업', 'color': '#edc4c9', 'destination': '백업 저장소'},
    'release': {'name': '데스크톱 배포본', 'color': '#eac9aa', 'destination': '릴리스 저장소'},
    'other': {'name': '기타 자료', 'color': '#d6d7d4', 'destination': '용도 확인'},
}


def git(root: Path, *args: str) -> str:
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                            encoding='utf-8', errors='replace', check=False)
    if result.returncode:
        # stderr can contain remote URLs; keep diagnostics bounded and local.
        raise RuntimeError(f"git {' '.join(args[:3])} failed ({result.returncode})")
    return result.stdout


def current_index_lfs(root: Path) -> list[dict]:
    """Read stage-0 pointer blobs from the index, including staged adds/removes.

    git lfs ls-files without a ref enumerates the checked-out branch and can
    still include a path removed with git rm --cached. Read the actual index.
    Small blobs are batched; large media bodies are never read.
    """
    entries = []
    for record in git(root, 'ls-files', '--stage', '-z').split('\0'):
        if not record:
            continue
        header, path = record.split('\t', 1)
        mode, oid, stage = header.split()
        if stage != '0':
            raise ValueError('Resolve Git index conflicts before updating this inventory')
        if mode in {'100644', '100755'}:
            entries.append((oid, path))
    oids = list(dict.fromkeys(oid for oid, _ in entries))
    if not oids:
        return []
    def batch(flag, selected):
        result = subprocess.run(['git', '-C', str(root), 'cat-file', flag],
            input=('\n'.join(selected) + '\n').encode('ascii'), capture_output=True)
        if result.returncode:
            raise RuntimeError('Unable to read Git index object metadata')
        return result.stdout
    metadata = batch('--batch-check', oids).decode('ascii').splitlines()
    small = []
    for line in metadata:
        fields = line.split()
        if len(fields) == 3 and fields[1] == 'blob' and 100 <= int(fields[2]) <= 1024:
            small.append(fields[0])
    pointers = {}
    if small:
        content = batch('--batch', small)
        offset = 0
        while offset < len(content):
            boundary = content.index(b'\n', offset)
            blob, kind, size = content[offset:boundary].decode('ascii').split()
            length = int(size)
            body = content[boundary + 1:boundary + 1 + length]
            offset = boundary + length + 2
            if kind != 'blob' or not body.startswith(b'version https://git-lfs.github.com/spec/v1\n'):
                continue
            oid = re.search(rb'(?m)^oid sha256:([0-9a-f]{64})$', body)
            byte_count = re.search(rb'(?m)^size ([0-9]+)$', body)
            if oid and byte_count:
                pointers[blob] = (oid.group(1).decode('ascii'), int(byte_count.group(1)))
    return [{'name': path, 'oid': pointers[blob][0], 'size': pointers[blob][1]}
            for blob, path in entries if blob in pointers]


def classify(path: str) -> str:
    p = PurePosixPath(path)
    if '.terminal-requests/' in path and '/frames/' in path:
        return 'frames'
    if p.suffix.lower() in VIDEO:
        return 'video'
    if path.startswith('research/assets/') and p.suffix.lower() == '.zip':
        return 'research'
    if path.endswith('.sql.gz'):
        return 'backup'
    if p.suffix.lower() in {'.exe', '.msi', '.pptx'}:
        return 'release'
    if p.suffix.lower() in {'.npy', '.npz'}:
        return 'features'
    if p.suffix.lower() in IMAGE:
        return 'images'
    return 'other'


def unique_sizes(files: list[dict]) -> dict[str, int]:
    sizes = {}
    for f in files:
        oid, size = f['oid'], int(f['size'])
        if oid in sizes and sizes[oid] != size:
            raise ValueError('Conflicting sizes for the same LFS OID')
        sizes[oid] = size
    return sizes


def safe_working_path(root: Path, path: str) -> Path:
    candidate = root.joinpath(*PurePosixPath(path).parts)
    if not candidate.resolve().is_relative_to(root.resolve()):
        raise ValueError('Tracked path escapes repository')
    return candidate


def working_state(path: Path, expected: int) -> tuple[str, int]:
    if path.is_symlink():
        return 'symlink', 0
    try:
        size = path.stat().st_size
        if not path.is_file():
            return 'missing', 0
        if size <= 1024:
            with path.open('rb') as stream:
                if stream.read(64).startswith(b'version https://git-lfs.github.com/spec/v1'):
                    return 'pointer', size
        return ('hydrated' if size == expected else 'size-mismatch'), size
    except FileNotFoundError:
        return 'missing', 0
    except OSError:
        return 'unreadable', 0


def cache_inventory(media: Path, current: dict[str, int], reachable: set[str] | None) -> dict:
    total = current_bytes = outside = objects = 0
    cache = {}
    errors = []
    if not media.is_dir():
        errors.append('LFS object directory is absent')
    def walk_error(error):
        errors.append(type(error).__name__)
    for directory, dirs, files in os.walk(media, onerror=walk_error, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(directory) / d).is_symlink()]
        for name in files:
            if not re.fullmatch(r'[0-9a-f]{64}', name):
                continue
            p = Path(directory) / name
            if p.is_symlink():
                continue
            try:
                size = p.stat().st_size
            except OSError as error:
                errors.append(type(error).__name__)
                continue
            if name in cache:
                errors.append('Duplicate object name in cache')
                continue
            cache[name] = size
            total += size
            objects += 1
            if name in current:
                current_bytes += size
            else:
                outside += size
    return {
        'bytes': total, 'objects': objects, 'current_bytes': current_bytes,
        'outside_current_bytes': outside,
        'outside_current_objects': len(set(cache) - set(current)),
        'not_in_scanned_refs_bytes': None if reachable is None else sum(
            size for oid, size in cache.items() if oid not in reachable),
        'missing_current_objects': len(set(current) - set(cache)),
        'size_mismatch_objects': sum(cache[oid] != size for oid, size in current.items() if oid in cache),
        'errors': errors[:20],
        'note': '현재 체크아웃 밖의 캐시도 다른 브랜치·stash·작업 이력에서 필요할 수 있습니다. 삭제 가능량이 아닙니다.',
    }


def read_manifest(root: Path, files: list[dict]) -> dict:
    manifest = root / 'video/manifest.csv'
    if not manifest.is_file():
        return {'available': False}
    with manifest.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    by_path = {f['path']: f for f in files if f['category'] == 'video'}
    known = {r.get('path') for r in rows}
    return {
        'available': True, 'rows': len(rows),
        'missing_lfs_paths': [r.get('path') for r in rows if r.get('path') not in by_path],
        'unregistered_lfs_videos': sorted(set(by_path) - known),
        'oid_mismatches': [r['path'] for r in rows if r.get('path') in by_path and
                           r.get('oid', '').removeprefix('sha256:') != by_path[r['path']]['oid']],
    }


def make_recommendations(files: list[dict]) -> list[dict]:
    rules = [
        ('trash', 'TRASH 보관 영상·자료', '폴더명만으로 삭제할 수 없습니다. 원본·라벨·실험 참조와 보존 책임자를 확인하세요.',
         '보존 검토', lambda f: 'TRASH' in PurePosixPath(f['path']).parts),
        ('research', '연구 압축자료 분리', '앱 배포에서 제외하고 연구 보관소로 분리할 후보입니다. 복원 가능성과 체크섬을 먼저 확인하세요.',
         '연구 보관소', lambda f: f['category'] == 'research'),
        ('frames', '분석 프레임 보관 정책', '원본·추출 설정·요청·응답 기록을 대조해 재생성 가능성을 확인한 뒤 TTL 적용을 검토하세요.',
         '작업 캐시', lambda f: f['category'] == 'frames'),
        ('features', '실험 특징 배열 분리', '재현 근거와 실행 기록을 유지하고 서비스 이미지에서는 제외할 후보입니다.',
         '연구 보관소', lambda f: f['category'] == 'features'),
        ('backup', 'DB 백업 별도 보관', '실제 PostgreSQL 볼륨과 구분합니다. 암호화·복원 검증·보존 주기를 가진 백업 저장소를 사용하세요.',
         '백업 저장소', lambda f: f['category'] == 'backup'),
    ]
    result = []
    for ident, title, description, destination, predicate in rules:
        selected = [f for f in files if predicate(f)]
        if selected:
            result.append({'id': ident, 'title': title, 'description': description,
                           'destination': destination, 'count': len(selected),
                           'bytes': sum(f['bytes'] for f in selected),
                           'unique_bytes': sum(unique_sizes([{'oid': f['oid'], 'size': f['bytes']} for f in selected]).values())})
    return result


def read_archive_details(root: Path, previous: dict | None = None) -> dict:
    """Read ZIP central directories only; retain unchanged per-archive summaries."""
    index_path = root / 'research/asset_index.json'
    if not index_path.is_file():
        return {'available': False}
    stat = index_path.stat()
    index_version = f'{stat.st_size}:{stat.st_mtime_ns}'
    previous = previous or {}
    old = previous.get('archives', {}) if previous.get('index_version') == index_version else {}
    index = json.loads(index_path.read_text(encoding='utf-8'))
    representatives = {}
    for path, oid in index.get('files', {}).items():
        representatives.setdefault(oid, path)
    archives = {}
    for name in index.get('archives', []):
        # Index names must remain basenames inside the assets directory.
        if Path(name).name != name or not name.endswith('.zip'):
            continue
        p = root / 'research/assets' / name
        if not p.is_file():
            archives[name] = {'state': 'missing', 'entries': 0, 'bytes': 0, 'groups': {}, 'extensions': {}}
            continue
        stat = p.stat()
        fingerprint = f'{stat.st_size}:{stat.st_mtime_ns}'
        if old.get(name, {}).get('fingerprint') == fingerprint:
            archives[name] = old[name]
            continue
        groups, extensions = {}, {}
        methods = set()
        entries = payload = compressed = unmapped = 0
        try:
            with zipfile.ZipFile(p) as archive:
                for entry in archive.infolist():
                    if entry.is_dir():
                        continue
                    original = representatives.get(entry.filename)
                    path = PurePosixPath(original or 'unmapped/' + entry.filename)
                    group, extension = '/'.join(path.parts[:2]), path.suffix.lower() or '(none)'
                    for mapping, key in ((groups, group), (extensions, extension)):
                        item = mapping.setdefault(key, {'count': 0, 'bytes': 0})
                        item['count'] += 1
                        item['bytes'] += entry.file_size
                    entries += 1
                    payload += entry.file_size
                    compressed += entry.compress_size
                    unmapped += original is None
                    methods.add(entry.compress_type)
            archives[name] = {'state': 'available', 'fingerprint': fingerprint, 'entries': entries,
                              'bytes': payload, 'zip_bytes': stat.st_size, 'compressed_bytes': compressed,
                              'unmapped': unmapped, 'stored_only': methods == {zipfile.ZIP_STORED},
                              'groups': groups, 'extensions': extensions}
        except (OSError, zipfile.BadZipFile):
            archives[name] = {'state': 'unreadable', 'fingerprint': fingerprint, 'entries': 0,
                              'bytes': 0, 'groups': {}, 'extensions': {}}
    groups, extensions = {}, {}
    for archive in archives.values():
        for field, combined in (('groups', groups), ('extensions', extensions)):
            for name, entry in archive[field].items():
                item = combined.setdefault(name, {'name': name, 'count': 0, 'bytes': 0})
                item['count'] += entry['count']
                item['bytes'] += entry['bytes']
    return {'available': True, 'index_version': index_version, 'archives': archives,
            'mapped_paths': len(index.get('files', {})), 'unique_entries': sum(a['entries'] for a in archives.values()),
            'payload_bytes': sum(a['bytes'] for a in archives.values()),
            'zip_bytes': sum(a.get('zip_bytes', 0) for a in archives.values()),
            'groups': sorted(groups.values(), key=lambda row: -row['bytes']),
            'extensions': sorted(extensions.values(), key=lambda row: -row['bytes']),
            'note': 'SHA256를 asset_index의 첫 원래 경로에 연결해 분류했습니다. 여러 경로가 참조하는 객체는 한 번만 집계합니다. ZIP 내용의 해시·CRC는 재검증하지 않았습니다.'}


def atomic_text(path: Path, text: str) -> None:
    """Readers see the complete old or new version, including bind-mounted reports."""
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(text, encoding='utf-8')
        # A Windows reader can briefly hold a report file open.
        import time
        for attempt in range(8):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(.05)
    finally:
        temporary.unlink(missing_ok=True)


def scan(root: Path, history: bool = True) -> dict:
    root = Path(git(root, 'rev-parse', '--show-toplevel').strip()).resolve()
    print('Reading current Git LFS inventory...', file=sys.stderr)
    raw = current_index_lfs(root)
    current = unique_sizes(raw)
    status = git(root, 'status', '--porcelain', '-uno')
    files = []
    for f in raw:
        path = f['name']
        try:
            state, size = working_state(safe_working_path(root, path), int(f['size']))
        except ValueError:
            state, size = 'outside-root', 0
        files.append({'path': path, 'bytes': int(f['size']), 'oid': f['oid'],
                      'category': classify(path), 'state': state, 'working_bytes': size})
    reachable = None
    history_summary = {'scanned': False, 'note': '전체 refs 스캔 생략'}
    if history:
        print('Reading locally known Git refs (no fetch)...', file=sys.stderr)
        all_files = json.loads(git(root, 'lfs', 'ls-files', '--all', '--json'))['files']
        all_sizes = unique_sizes(all_files)
        reachable = set(all_sizes)
        history_summary = {'scanned': True, 'unique_objects': len(all_sizes),
                           'unique_bytes': sum(all_sizes.values()),
                           'outside_current_bytes': sum(size for oid, size in all_sizes.items() if oid not in current),
                           'note': '로컬에 알려진 전체 refs의 고유 OID 기준입니다. 원격 서버의 과금 용량이 아닙니다.'}
    env = dict(line.split('=', 1) for line in git(root, 'lfs', 'env').splitlines() if '=' in line)
    if not env.get('LocalMediaDir'):
        raise RuntimeError('Git LFS did not report LocalMediaDir')
    media = Path(env['LocalMediaDir'])
    if not media.is_absolute():
        media = root / media
    print('Measuring local LFS objects...', file=sys.stderr)
    cache = cache_inventory(media, current, reachable)
    groups = defaultdict(list)
    for f in files:
        groups[f['oid']].append(f)
    duplicates = [{'oid': oid, 'bytes': group[0]['bytes'], 'paths': [f['path'] for f in group],
                   'extra_logical_bytes': (len(group) - 1) * group[0]['bytes']}
                  for oid, group in groups.items() if len(group) > 1]
    duplicates.sort(key=lambda g: -g['extra_logical_bytes'])
    states = Counter(f['state'] for f in files)
    drive = shutil.disk_usage(root)
    labels = [p for p in git(root, 'ls-files', '-z').split('\0') if p.endswith('.csv') and
              PurePosixPath(p).name.startswith('labels') and p.startswith('video/')]
    return {
        'schema_version': 1, 'generated_at': datetime.now(timezone.utc).isoformat(),
        'repository': root.name, 'commit': git(root, 'rev-parse', 'HEAD').strip(),
        'branch': git(root, 'rev-parse', '--abbrev-ref', 'HEAD').strip(),
        'inventory_scope': 'current index and working tree', 'tracked_changes_present': bool(status.strip()),
        'categories': CATEGORIES, 'files': files,
        'summary': {'files': len(files), 'logical_bytes': sum(f['bytes'] for f in files),
                    'unique_objects': len(current), 'unique_bytes': sum(current.values()),
                    'working_bytes': sum(f['working_bytes'] for f in files),
                    'hydrated_bytes': sum(f['working_bytes'] for f in files if f['state'] == 'hydrated'),
                    'states': dict(states), 'duplicate_path_bytes': sum(g['extra_logical_bytes'] for g in duplicates),
                    'label_csv_files': len(labels)},
        'cache': cache, 'history': history_summary, 'duplicates': duplicates,
        'disk': {'total': drive.total, 'used': drive.used, 'free': drive.free},
        'manifest': read_manifest(root, files), 'recommendations': make_recommendations(files),
        'assets_analysis': read_archive_details(root),
        'limits': ['Git LFS 원격 과금 용량·다른 PC·DB 볼륨·미추적 파일은 측정하지 않습니다.',
                   '바이트 수는 논리 크기이며 NTFS 압축·하드링크·중복 제거의 실제 할당량과 다를 수 있습니다.',
                   '전체 해시 재계산과 원격 서버의 복원 가능 여부는 검증하지 않습니다.'],
    }


def write_report(data: dict, output: Path, copy_assets: bool = True) -> None:
    output.mkdir(parents=True, exist_ok=True)
    # Known report files only; never delete existing directory contents.
    if copy_assets:
        for name in ('index.html', 'style.css', 'app.js'):
            atomic_text(output / name, (HERE / 'web' / name).read_text(encoding='utf-8'))
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    # External script makes file:// work. Escape HTML delimiters for safe reuse.
    safe = payload.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    atomic_text(output / 'data.js', 'window.STORAGE_AUDIT=' + safe + ';\n')
    atomic_text(output / 'data.json', payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=HERE.parents[1])
    parser.add_argument('--output', type=Path, default=HERE / 'output')
    parser.add_argument('--skip-history', action='store_true', help='Skip locally known ref inventory')
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    # Do not allow accidental overwrite of source or repository root.
    output = args.output.resolve()
    source = HERE.resolve()
    repo = Path(git(args.repo, 'rev-parse', '--show-toplevel').strip()).resolve()
    if output == repo or output == source or output == source / 'web' or repo.is_relative_to(output):
        parser.error('Choose a dedicated report output directory')
    if any((output / name).exists() for name in ('AGENTS.md', '.git', 'scan.py')):
        parser.error('Output directory contains repository/source files')
    data = scan(repo, not args.skip_history)
    write_report(data, output)
    print(json.dumps({'report': str(output / 'index.html'), 'summary': data['summary'],
                      'cache': data['cache'], 'history': data['history']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
