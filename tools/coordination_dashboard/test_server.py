import http.client
import os
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import server


class EvidenceSemantics(unittest.TestCase):
    def test_bounded_read_is_closed_before_parsing_or_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'status.json'
            next_path = Path(tmp) / 'next.json'
            path.write_bytes(b'{"version":1}')
            next_path.write_bytes(b'{"version":2}')
            raw = server.read_bytes_bounded(path)
            os.replace(next_path, path)
            self.assertEqual(json.loads(raw), {'version': 1})
            self.assertEqual(server.read_json(path), {'version': 2})
            path.unlink()
            self.assertFalse(path.exists())

    def test_bounded_reader_preserves_missing_and_size_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'missing.json'
            self.assertIn('read_error', server.read_json(path))
            path.write_bytes(b'12345')
            with self.assertRaises(ValueError):
                server.read_bytes_bounded(path, limit=4)
    def test_terminal_evidence_wins_over_stale_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            run = base / 'runs/attempt1'
            run.mkdir(parents=True)
            (run / 'progress.json').write_text('{"status":"RUNNING"}')
            (run / 'completion.json').write_text('{"status":"COMPLETE","promotion_allowed":false,"research_complete":false}')
            with patch.object(server, 'RESEARCH', base):
                data = server.collect_runs()[0]
            self.assertEqual(data['status'], 'COMPLETE')
            self.assertFalse(data['promotion_allowed'])
            self.assertFalse(data['research_complete'])

    def test_read_failure_is_not_success_and_updates_are_observed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'status.json'
            path.write_text('{"state":')
            self.assertIn('read_error', server.read_json(path))
            path.write_text('{"state":"VERIFYING"}')
            self.assertEqual(server.read_json(path)['state'], 'VERIFYING')

    def test_native_failure_does_not_become_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            run = base / 'runs/native_exit'
            run.mkdir(parents=True)
            (run / 'progress.json').write_text('{"status":"RUNNING"}')
            (run / 'failure.json').write_text('{"stage":"native_exit","status":"FAILED"}')
            with patch.object(server, 'RESEARCH', base):
                self.assertEqual(server.collect_runs()[0]['status'], 'FAILED')

    def test_posthoc_native_exit_is_labeled_and_not_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            run = base / 'runs/native_exit'
            run.mkdir(parents=True)
            (run / 'external_failure_receipt.json').write_text('{"exit_code":1,"stage":"cuda","recorded_at":"2026-10-26T00:00:00Z"}')
            with patch.object(server, 'RESEARCH', base):
                result = server.collect_runs()[0]
            self.assertEqual(result['status'], 'FAILED')
            self.assertTrue(result['posthoc_failure_receipt'])


class ReadOnlyHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.httpd.server_port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()

    def request(self, method, path, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        conn.request(method, path, headers=headers or {})
        result = conn.getresponse()
        body = result.read()
        conn.close()
        return result.status, body

    def test_host_and_origin_boundary(self):
        self.assertEqual(self.request('GET', '/api/health')[0], 200)
        self.assertEqual(self.request('GET', '/api/health', {'Host':'evil.invalid'})[0], 403)
        self.assertEqual(self.request('GET', '/api/health', {'Origin':'https://evil.invalid'})[0], 403)

    def test_no_repository_file_or_mutation_api(self):
        self.assertEqual(self.request('POST', '/api/state')[0], 405)
        self.assertEqual(self.request('GET', '/.env')[0], 404)
        self.assertEqual(self.request('GET', '/api/run?id=../../.env')[0], 400)
        self.assertEqual(self.request('GET', '/api/run?id=..')[0], 400)

    def test_registered_assets_are_readable(self):
        status, data = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn('운영 관측실'.encode(), data)

    def test_same_run_name_is_scoped_to_registered_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sources = []
            for name, state in [('reviewed', 'COMPLETE'), ('ai100', 'FAILED')]:
                root = base / name
                folder = root / 'runs/baseline'
                folder.mkdir(parents=True)
                (folder / 'completion.json').write_text(json.dumps({'status': state}))
                sources.append({'id': name, 'root': root})
            with patch.object(server, 'research_sources', return_value=sources):
                status, body = self.request('GET', '/api/run?id=baseline&source=ai100')
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)['files']['completion.json']['data']['status'], 'FAILED')
                self.assertEqual(self.request('GET', '/api/run?id=baseline&source=unregistered')[0], 404)


class SourceBoundary(unittest.TestCase):
    def test_configuration_cannot_select_outside_experiment_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = {'research': [
                {'id': 'valid', 'path': 'experiments/boundary_detection/example'},
                {'id': 'bad', 'path': '../outside'},
                {'id': 'badid/secret', 'path': 'experiments/boundary_detection/example'}]}
            (root / 'sources.json').write_text(json.dumps(config))
            with patch.object(server, 'ROOT', root), patch.object(server, 'HERE', root):
                selected = server.research_sources()
            self.assertEqual([s['id'] for s in selected], ['valid'])


if __name__ == '__main__':
    unittest.main()
