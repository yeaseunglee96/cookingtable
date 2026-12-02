"""Verify inventory accounting and that the report server exposes only its assets."""
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
import importlib.util
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile
from tools.storage_audit import watch
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


scan = module('storage_scan', ROOT / 'tools/storage_audit/scan.py')
serve = module('storage_serve', ROOT / 'tools/storage_audit/serve.py')


class InventoryTests(unittest.TestCase):
    def test_asset_archives_map_hashes_to_original_paths_without_extracting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'research/assets').mkdir(parents=True)
            index = {'files': {'experiments/old/frames/one.png': 'a' * 64,
                               'experiments/old/other.png': 'a' * 64}, 'archives': ['assets_000.zip']}
            (root / 'research/asset_index.json').write_text(json.dumps(index))
            archive = root / 'research/assets/assets_000.zip'
            with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_STORED) as z:
                z.writestr('a' * 64, b'12345678')
            result = scan.read_archive_details(root)
            self.assertEqual(result['unique_entries'], 1)
            self.assertEqual(result['mapped_paths'], 2)
            self.assertEqual(result['groups'][0]['name'], 'experiments/old')
            self.assertEqual(result['payload_bytes'], 8)
            self.assertTrue(result['archives']['assets_000.zip']['stored_only'])
            with patch.object(zipfile, 'ZipFile', side_effect=AssertionError('Unchanged ZIP must be reused')):
                self.assertEqual(scan.read_archive_details(root, result), result)
            archive.unlink()
            after = scan.read_archive_details(root, result)
            self.assertEqual(after['payload_bytes'], 0)
            self.assertEqual(after['archives']['assets_000.zip']['state'], 'missing')

    def test_real_git_lfs_inventory_and_snapshot_reconcile_without_modification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'repo'
            root.mkdir()
            def git(*args):
                return subprocess.run(['git', '-C', str(root), *args], check=True,
                                      capture_output=True, encoding='utf-8').stdout
            git('init')
            git('config', 'user.name', 'Storage audit test')
            git('config', 'user.email', 'audit-test@example.invalid')
            git('lfs', 'install', '--local')
            (root / '.gitattributes').write_text('*.mp4 filter=lfs diff=lfs merge=lfs -text\n')
            video = root / 'video'
            video.mkdir()
            content = b'fake-media-for-inventory\0' * 200
            (video / 'one.mp4').write_bytes(content)
            (video / 'copy.mp4').write_bytes(content)
            (video / 'labels_test.csv').write_text('start_s,end_s,label\n0,1,Stir\n')
            git('add', '.')
            git('commit', '-m', 'fixture')
            before = git('status', '--porcelain')
            report = scan.scan(root)
            self.assertEqual(report['summary']['files'], 2)
            self.assertEqual(report['summary']['logical_bytes'], len(content) * 2)
            self.assertEqual(report['summary']['unique_bytes'], len(content))
            self.assertEqual(report['summary']['label_csv_files'], 1)
            self.assertEqual(report['cache']['current_bytes'], len(content))
            self.assertEqual(report['history']['unique_bytes'], len(content))
            self.assertEqual(len(report['duplicates']), 1)
            self.assertEqual(report['summary']['working_bytes'], len(content) * 2)
            self.assertEqual(git('status', '--porcelain'), before)
            self.assertEqual((video / 'one.mp4').read_bytes(), content)
            scan.write_report(report, Path(directory) / 'report')
            self.assertNotIn(str(root), (Path(directory) / 'report/data.json').read_text(encoding='utf-8'))

    def test_same_oid_two_paths_count_once_but_conflicting_size_fails(self):
        records = [{'oid': 'a', 'size': 42}, {'oid': 'a', 'size': 42}, {'oid': 'b', 'size': 8}]
        self.assertEqual(sum(scan.unique_sizes(records).values()), 50)
        with self.assertRaises(ValueError):
            scan.unique_sizes(records + [{'oid': 'a', 'size': 40}])

    def test_unhydrated_pointer_is_not_counted_as_original_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'video.mp4'
            p.write_text('version https://git-lfs.github.com/spec/v1\noid sha256:' + 'a' * 64 + '\nsize 9999999\n')
            self.assertEqual(scan.working_state(p, 9999999), ('pointer', p.stat().st_size))
            p.write_bytes(b'1234')
            self.assertEqual(scan.working_state(p, 4), ('hydrated', 4))
            self.assertEqual(scan.working_state(p, 5), ('size-mismatch', 4))
            p.unlink()
            self.assertEqual(scan.working_state(p, 4), ('missing', 0))

    def test_cache_outside_current_is_not_labeled_safe_to_delete(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ('a' * 64)).write_bytes(b'1234')
            (root / ('b' * 64)).write_bytes(b'12345678')
            (root / 'incomplete.tmp').write_bytes(b'123')
            data = scan.cache_inventory(root, {'a' * 64: 4}, {'a' * 64, 'b' * 64})
            self.assertEqual((data['bytes'], data['current_bytes'], data['outside_current_bytes']), (12, 4, 8))
            self.assertEqual(data['not_in_scanned_refs_bytes'], 0)
            self.assertEqual(len(list(root.iterdir())), 3)
            self.assertIn('삭제 가능량이 아닙니다', data['note'])

    def test_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                scan.safe_working_path(Path(directory), '../outside')

    def test_trash_frames_remain_frames_and_plans_can_overlap(self):
        path = 'video/TRASH/food/movie.terminal-requests/run/frames/00001.jpg'
        self.assertEqual(scan.classify(path), 'frames')
        recommendations = scan.make_recommendations([{'path': path, 'oid': 'a', 'bytes': 100, 'category': 'frames'}])
        self.assertEqual({r['id'] for r in recommendations}, {'trash', 'frames'})
        self.assertTrue(all(r['bytes'] == 100 for r in recommendations))

    def test_report_does_not_interpret_paths_as_html(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = {'path': '</script><script>alert(1)</script>', 'name': '조리 영상'}
            scan.write_report(data, root)
            self.assertEqual(json.loads((root / 'data.json').read_text(encoding='utf-8')), data)
            script = (root / 'data.js').read_text(encoding='utf-8')
            self.assertNotIn('</script>', script)
            self.assertIn('\\u003c', script)


class ReportServerTests(unittest.TestCase):
    def test_allowlist_head_and_get_and_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'index.html').write_text('report', encoding='utf-8')
            (root / '.env').write_text('PRIVATE=do-not-serve', encoding='utf-8')
            (root / 'extra.txt').write_text('unintended file', encoding='utf-8')
            handler = partial(serve.ReportHandler, directory=str(root))
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f'http://127.0.0.1:{server.server_port}'
                with urlopen(base + '/') as response:
                    self.assertEqual(response.read(), b'report')
                    self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
                (root / 'data.json').write_text('{}')
                with urlopen(base + '/api/status') as response:
                    status = json.loads(response.read())
                    self.assertIsInstance(status['version'], str)
                    self.assertFalse(status['watcher']['active'])
                (root / 'live.json').write_text(json.dumps({'state': 'watching', 'heartbeat_at': watch.now()}))
                with urlopen(base + '/api/status') as response:
                    self.assertTrue(json.loads(response.read())['watcher']['active'])
                for path in ['/.env', '/extra.txt', '/../.env', '/%2e%2e/.env']:
                    with self.subTest(path=path), self.assertRaises(HTTPError) as caught:
                        urlopen(base + path)
                    self.assertEqual(caught.exception.code, 404)
                from urllib.request import Request
                with self.assertRaises(HTTPError) as caught:
                    urlopen(Request(base + '/index.html', method='POST', data=b'changed'))
                self.assertEqual(caught.exception.code, 501)
                self.assertEqual((root / 'index.html').read_text(), 'report')
            finally:
                server.shutdown()
                thread.join()
                server.server_close()


class IncrementalTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('watchdog'), 'Optional watchdog dependency is not installed')
    def test_native_events_update_existing_report_for_delete_restore_rename_and_git_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root, output = Path(directory) / 'repo', Path(directory) / 'report'
            root.mkdir()
            def git(*args):
                return subprocess.run(['git', '-C', str(root), *args], check=True,
                    capture_output=True, encoding='utf-8').stdout
            git('init')
            git('config', 'user.name', 'Storage watcher test')
            git('config', 'user.email', 'watch-test@example.invalid')
            git('lfs', 'install', '--local')
            (root / '.gitattributes').write_text('*.mp4 filter=lfs diff=lfs merge=lfs -text\n')
            folder = root / 'video/조리'
            folder.mkdir(parents=True)
            one = folder / 'one.mp4'
            one.write_bytes(b'fixture-only-media' * 100)
            git('add', '.')
            git('commit', '-m', 'fixture')
            original = scan.scan(root)
            scan.write_report(original, output)
            process = subprocess.Popen([sys.executable, str(ROOT / 'tools/storage_audit/watch.py'),
                '--repo', str(root), '--output', str(output)], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
            def await_report(predicate, timeout=12):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    self.assertIsNone(process.poll(), 'Watcher exited unexpectedly')
                    try:
                        current = json.loads((output / 'data.json').read_text(encoding='utf-8'))
                        if predicate(current):
                            return current
                    except (OSError, ValueError):
                        pass
                    time.sleep(.1)
                self.fail('Filesystem event was not reflected before timeout')
            try:
                await_report(lambda d: 'live_update' in d)
                size = one.stat().st_size
                one.unlink()
                removed = await_report(lambda d: d['summary']['states'].get('missing') == 1)
                self.assertEqual(removed['summary']['working_bytes'], 0)
                self.assertEqual(removed['summary']['logical_bytes'], size)
                self.assertEqual(removed['generated_at'], original['generated_at'])
                self.assertFalse(removed['live_update']['full_history_rescanned'])
                one.write_bytes(b'fixture-only-media' * 100)
                await_report(lambda d: d['summary']['working_bytes'] == size)
                moved = root / 'moved'
                folder.rename(moved)
                await_report(lambda d: d['summary']['working_bytes'] == 0)
                moved.rename(folder)
                await_report(lambda d: d['summary']['working_bytes'] == size)
                git('rm', '--cached', 'video/조리/one.mp4')
                changed_index = await_report(lambda d: len(d['files']) == 0)
                self.assertTrue(changed_index['history']['stale'])
                self.assertTrue(one.exists(), 'Index reconciliation must not delete the work file')
                added = folder / 'new.mp4'
                added.write_bytes(b'new-fixture-media' * 100)
                git('add', 'video/조리/new.mp4')
                await_report(lambda d: len(d['files']) == 1 and d['files'][0]['path'].endswith('new.mp4'))
            finally:
                process.terminate()
                process.wait(timeout=10)

    def test_delete_restore_rename_and_cache_removal_do_not_run_git_or_full_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'video/조리 영상'
            folder.mkdir(parents=True)
            one = folder / 'one.mp4'
            one.write_bytes(b'12345678')
            media = root / '.git/lfs/objects'
            object_path = media / 'aa' / 'aa' / ('a' * 64)
            object_path.parent.mkdir(parents=True)
            object_path.write_bytes(b'12345678')
            inventory = watch.IncrementalInventory.__new__(watch.IncrementalInventory)
            inventory.root, inventory.output, inventory.media, inventory.gitdir = root, root / 'output', media, root / '.git'
            inventory.files = {'video/조리 영상/one.mp4': {'path': 'video/조리 영상/one.mp4', 'oid': 'a' * 64,
                'bytes': 8, 'category': 'video', 'working_bytes': 8, 'state': 'hydrated'}}
            inventory.cache = {'aa/aa/' + 'a' * 64: {'oid': 'a' * 64, 'bytes': 8}}
            inventory.assets_dirty = inventory.history_dirty = False
            with patch.object(watch.audit, 'git', side_effect=AssertionError('Must not query Git after file deletion')):
                one.unlink()
                self.assertEqual(inventory.apply_paths([(str(one), False)]), 1)
                self.assertEqual(inventory.files['video/조리 영상/one.mp4']['working_bytes'], 0)
                self.assertEqual(inventory.files['video/조리 영상/one.mp4']['bytes'], 8)
                one.write_bytes(b'12345678')
                self.assertEqual(inventory.apply_paths([(str(one), False)]), 1)
                moved = root / 'moved'
                folder.rename(moved)
                self.assertEqual(inventory.apply_paths([(str(folder), False), (str(moved), False)]), 1)
                self.assertEqual(inventory.files['video/조리 영상/one.mp4']['state'], 'missing')
                object_path.unlink()
                self.assertEqual(inventory.apply_paths([(str(object_path.parent), True)]), 1)
                self.assertEqual(inventory.cache, {})
            self.assertEqual(inventory.files['video/조리 영상/one.mp4']['bytes'], 8)

    def test_live_summary_does_not_remove_git_reference_when_local_file_is_deleted(self):
        report = {'files': [
            {'path': 'video/one.mp4', 'oid': 'a', 'bytes': 10, 'working_bytes': 0, 'state': 'missing', 'category': 'video'},
            {'path': 'video/copy.mp4', 'oid': 'a', 'bytes': 10, 'working_bytes': 10, 'state': 'hydrated', 'category': 'video'}],
            'summary': {}}
        watch.summarize(report)
        self.assertEqual(report['summary']['working_bytes'], 10)
        self.assertEqual(report['summary']['logical_bytes'], 20)
        self.assertEqual(report['summary']['unique_bytes'], 10)
        self.assertEqual(report['summary']['states']['missing'], 1)


if __name__ == '__main__':
    unittest.main()
