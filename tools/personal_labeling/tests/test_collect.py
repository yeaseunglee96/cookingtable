"""Pure validation and loopback hashing tests; no production labels are written."""
import copy
import hashlib
import http.client
import importlib.util
import json
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result)
    return result


collect = module('collect', ROOT / 'collect.py')
start = module('start', ROOT / 'start.py')


def document():
    v = collect.load_registry()['videos'][0]
    return {'tool': 'robotable-personal-labeling', 'schema_version': 1,
            'provenance': {'annotator_type': 'human', 'model_calls': 0},
            'videos': [{**v, 'nominal_fps': v['fps'], 'filename': Path(v['lfs_path']).name,
                        'annotation': {'author': '테스트 작성자', 'completed': False,
                                       'segments': [{'id': 'test-segment', 'start_s': 0, 'end_s': 1,
                                                     'label': '검증용', 'notes': '', 'uncertain': False}]}}]}


class Validation(unittest.TestCase):
    def test_identity_uses_hash_and_duplicate_content_ignores_export_time(self):
        data = document(); one = collect.validate_document(data, collect.load_registry())
        data['created_at'] = 'different'; data['videos'][0]['filename'] = 'renamed.mp4'
        self.assertEqual(one, collect.validate_document(data, collect.load_registry()))

    def test_authors_and_revisions_remain_separate(self):
        data = document(); one = collect.validate_document(data, collect.load_registry())[0]
        data['videos'][0]['annotation']['author'] = 'another'
        two = collect.validate_document(data, collect.load_registry())[0]
        self.assertNotEqual(one['submission_id'], two['submission_id'])
        data['videos'][0]['annotation']['segments'][0]['label'] = 'revision'
        self.assertNotEqual(two['submission_id'], collect.validate_document(data, collect.load_registry())[0]['submission_id'])

    def test_invalid_inputs_rejected(self):
        for field, value in [('sha256', '0'*64), ('duration_s', 9999), ('nominal_fps', 5), ('file_size', 1)]:
            data = document(); data['videos'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): collect.validate_document(data, collect.load_registry())
        data = document(); data['videos'][0]['annotation']['author'] = ' '
        with self.assertRaises(ValueError): collect.validate_document(data, collect.load_registry())
        data = document(); seg = copy.deepcopy(data['videos'][0]['annotation']['segments'][0]); seg.update(id='overlap', start_s=.5, end_s=2)
        data['videos'][0]['annotation']['segments'].append(seg)
        with self.assertRaises(ValueError): collect.validate_document(data, collect.load_registry())
        data = document(); data['videos'][0]['annotation']['segments'][0]['end_s'] = float('nan')
        with self.assertRaises(ValueError): collect.validate_document(data, collect.load_registry())


class HashEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(start.Handler, directory=str(ROOT)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def test_full_bytes_hash_and_no_original_file_write(self):
        body = b'video-fixture' * 300000
        client = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
        client.request('POST', '/api/hash', body, {'Content-Type': 'application/octet-stream'})
        response = client.getresponse(); data = json.loads(response.read()); client.close()
        self.assertEqual(response.status, 200)
        self.assertEqual(data['sha256'], hashlib.sha256(body).hexdigest())
        self.assertEqual(data['file_size'], len(body)); self.assertIsNone(data['registered'])

    def test_cross_origin_rejected(self):
        client = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
        client.request('POST', '/api/hash', b'test', {'Origin': 'https://example.invalid'})
        response = client.getresponse(); response.read(); client.close()
        self.assertEqual(response.status, 403)


if __name__ == '__main__': unittest.main()
