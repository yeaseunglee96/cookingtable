"""Safety/control checks independent of model inference and historical experiments."""
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from media_worker import Rejected, run_native, validate_input, worker_lock
from service_worker import API, inspect


class WorkerSafety(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / 'input.mp4'
        self.source.write_bytes(b'corrupt media, never a recipe result')
        self.sha = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def test_hash_and_approved_root_enforced(self):
        with self.assertRaisesRegex(Rejected, 'hash_mismatch'):
            validate_input(self.source, self.root, '0' * 64)
        child = self.root / 'approved'
        child.mkdir()
        with self.assertRaisesRegex(Rejected, 'outside_approved_root'):
            validate_input(self.source, child, self.sha)

    def test_exclusive_worker_no_automatic_stale_reclamation(self):
        with worker_lock(self.root / 'locks', 'one-origin'):
            with self.assertRaisesRegex(Rejected, 'duplicate_worker'):
                with worker_lock(self.root / 'locks', 'one-origin'):
                    self.fail('second worker ran')
        with worker_lock(self.root / 'locks', 'one-origin'):
            pass

    def test_service_lock_shared_across_output_directories_and_origin_slash(self):
        origin = 'http://127.0.0.1:9'
        with worker_lock(Path(tempfile.gettempdir()) / 'robotable-media-worker-locks', origin):
            result = subprocess.run([sys.executable, str(Path(__file__).with_name('service_worker.py')),
                '--origin', origin + '/', '--out', str(self.root / 'different-output'),
                '--request-id', '00000000-0000-0000-0000-000000000001'],
                env=dict(os.environ, ROBOTABLE_WORKER_USER='test-only', ROBOTABLE_WORKER_PASSWORD='test-only'),
                capture_output=True, text=True, timeout=3)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['error_code'], 'duplicate_worker_lock')
        self.assertFalse((self.root / 'different-output').exists())

    def test_global_queue_requires_separate_explicit_optin(self):
        result = subprocess.run([sys.executable, str(Path(__file__).with_name('service_worker.py')),
            '--origin', 'http://127.0.0.1:9', '--out', str(self.root / 'must-not-run')],
            env=dict(os.environ, ROBOTABLE_WORKER_USER='test-only', ROBOTABLE_WORKER_PASSWORD='test-only'),
            capture_output=True, text=True, timeout=3)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['error_code'], 'explicit_request_or_queue_optin_required')
        self.assertFalse((self.root / 'must-not-run').exists())

    def test_stale_heartbeat_kills_native_child(self):
        def stale():
            raise Rejected('service_http_409')
        start = time.perf_counter()
        with self.assertRaisesRegex(Rejected, 'service_http_409'):
            run_native([sys.executable, '-c', 'import time;time.sleep(10)'], self.root, 'stale', tick=stale)
        self.assertLess(time.perf_counter() - start, 3)

    def test_timeout_and_output_limits_kill_native_process(self):
        with self.assertRaisesRegex(Rejected, 'processing_timeout'):
            run_native([sys.executable, '-c', 'import time;time.sleep(10)'], self.root, 'timeout', timeout_s=.05)
        with self.assertRaisesRegex(Rejected, 'output_limit'):
            run_native([sys.executable, '-c', 'print("x"*4096)'], self.root, 'output', max_stdout=16)

    def test_external_origins_and_paths_rejected(self):
        for origin in ['https://example.com', 'http://localhost:8000', 'http://127.0.0.1:8000/a', 'http://127.0.0.1:8000?x=y']:
            with self.assertRaises(Rejected):
                API(origin, 'worker', 'test-only')
        with self.assertRaisesRegex(Rejected, 'invalid_internal_path'):
            API('http://127.0.0.1:8000', 'worker', 'test-only').json('GET', 'https://example.com')

    def test_redirect_not_followed(self):
        class Redirect(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header('Location', 'http://example.com')
                self.end_headers()
            def log_message(self, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Redirect)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with self.assertRaisesRegex(Rejected, 'redirect_refused'):
                API(f'http://127.0.0.1:{server.server_port}', 'worker', 'test-only').json('GET', '/internal/v1/test')
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_actual_corrupt_media_rejected_no_manifest(self):
        out = self.root / 'corrupt'
        out.mkdir()
        with self.assertRaises(Rejected):
            inspect(self.source, self.sha, self.source.stat().st_size, 'media:test', out)
        self.assertFalse((out / 'manifest.json').exists())


if __name__ == '__main__':
    unittest.main()
