"""Verify merged source identities and portable evidence without starting a service/job."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'docs/handoffs/S15P31E109-237/integration.json'


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(state_root, reader_tests=False):
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    for lane, source in manifest['inputs'].items():
        subprocess.run(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', source['commit'], 'HEAD'], check=True)
        for path in source['paths']:
            expected = git('ls-tree', '-r', source['commit'], '--', path)
            assert expected, (lane, path, 'empty source tree')
            assert expected == git('ls-tree', '-r', 'HEAD', '--', path), (lane, path, 'source tree differs')
    for path, expected in manifest['recovery_bundles'].items():
        assert sha((ROOT / path).read_bytes()) == expected, (path, 'bundle SHA mismatch or LFS pointer')
    bundle = ROOT / 'services/request-service/recovery/local-service-20261027.tar.gz'
    with tarfile.open(bundle, 'r:gz') as archive:
        data = {entry.name: archive.extractfile(entry).read() for entry in archive if entry.isfile()}
    db = json.loads(data['manifest.json'])
    for path, item in db['files'].items():
        assert sha(data[path]) == item['sha256'] and len(data[path]) == item['bytes'], path
    for item in db['tables'].values():
        assert sha(gzip.decompress(data[item['file']])) == item['copy_sha256'], item['file']
    for item in db['migrations']:
        assert sha(data[item['file']]) == item['sha256'], item['file']
    sys.path.insert(0, str(ROOT / 'tools/code_reader'))
    import server as reader
    registry = json.loads((ROOT / 'services/request-service/recovery/reader-roots.relative.json').read_text())
    state_root = state_root.resolve(strict=True)
    sources = 0
    for key, relative in registry.items():
        own_root = (state_root / relative).resolve(strict=True)
        assert own_root.is_relative_to(state_root), key
        lesson = reader.load_lesson(key, own_root)
        for source_id in lesson['sources']:
            reader.read_source(lesson, source_id, own_root)
            sources += 1
        reader.LESSON_ROOTS[key] = own_root
    if reader_tests:
        suite = unittest.defaultTestLoader.discover(str(ROOT / 'tools/code_reader'), pattern='test_reader.py')
        result = unittest.TextTestRunner(verbosity=1).run(suite)
        assert result.wasSuccessful(), 'Reader tests failed'
    print(json.dumps({'status': 'PASS', 'head': git('rev-parse', 'HEAD'), 'merged_lanes': len(manifest['inputs']),
                      'component_git_trees_unchanged': True, 'recovery_tables': len(db['tables']),
                      'recovery_files': len(db['files']), 'reader_roots': len(registry), 'reader_source_entries': sources,
                      'database_restore_performed': False, 'model_calls': 0}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state-root', type=Path, required=True, help='NEW directory previously extracted with extract_reader_snapshots.py')
    parser.add_argument('--reader-tests', action='store_true')
    args = parser.parse_args()
    verify(args.state_root, args.reader_tests)
