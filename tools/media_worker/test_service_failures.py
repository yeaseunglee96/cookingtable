"""Task218 service failure categorization; fixtures are not media/inference benchmarks."""
import hashlib
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import URLError
import uuid

import service_worker as worker


class ServiceFailureTests(unittest.TestCase):
    def test_actual_http_503_and_409_have_separate_retry_scope(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                status=503 if self.path.endswith('503') else 409
                self.send_response(status);self.end_headers();self.wfile.write(b'{}')
            def log_message(self,*args):pass
        server=HTTPServer(('127.0.0.1',0),Handler);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            api=worker.API(f'http://127.0.0.1:{server.server_port}','fixture-worker','test-only')
            for status,code,retry in [(503,'service_operation_failed',True),(409,'worker_service_rejected',False)]:
                with self.subTest(status=status),self.assertRaises(worker.ServiceFailure) as result:
                    api.json('GET','/internal/v1/test/'+str(status))
                error=result.exception
                self.assertEqual((error.failure_code,error.retryable,error.http_status),(code,retry,status))
        finally:server.shutdown();thread.join();server.server_close()

    def test_open_read_close_transport_and_invalid_service_json_are_not_media(self):
        api=worker.API('http://127.0.0.1:9','fixture-worker','test-only')
        with patch.object(api.opener,'open',side_effect=URLError('not copied into receipts')):
            with self.assertRaises(worker.ServiceFailure) as result:api.json('GET','/internal/v1/test')
            self.assertEqual(worker.fenced_failure(result.exception,'decode'),('service_operation_failed',True))
        class Broken(io.BytesIO):
            def read(self,*args):raise IncompleteRead(b'private partial body',1)
        with patch.object(api.opener,'open',return_value=Broken()):
            with self.assertRaisesRegex(worker.ServiceFailure,'service_transport_failed'):api.json('GET','/internal/v1/test')
        class CloseBroken(io.BytesIO):
            def __exit__(self,*args):super().__exit__(*args);raise ConnectionResetError('private socket detail')
        with patch.object(api.opener,'open',return_value=CloseBroken(b'{}')):
            with self.assertRaisesRegex(worker.ServiceFailure,'service_transport_failed'):api.json('GET','/internal/v1/test')
        for raw in [b'{',b'[]',b'\xff']:
            with self.subTest(raw=raw),patch.object(api.opener,'open',return_value=io.BytesIO(raw)):
                with self.assertRaises(worker.ServiceFailure) as result:api.json('GET','/internal/v1/test')
                self.assertEqual(worker.fenced_failure(result.exception,'probe'),('worker_service_rejected',False))

    def test_after_claim_failure_fenced_code_and_failed_report_preserves_original(self):
        class FakeAPI:
            def __init__(self,error,report_error=False):self.error=error;self.report_error=report_error;self.fail_path=None
            def json(self,method,path,*args,**kwargs):
                if path.endswith('/claim'):
                    return {'attempt_id':str(uuid.uuid4()),'request_id':str(uuid.uuid4()),'lease_epoch':1,'input_ref':'media:'+str(uuid.uuid4()),
                            'adapter_mode':'local-media','input':{'sha256':'a'*64,'size_bytes':12}}
                if '/fail?' in path:
                    self.fail_path=path
                    if self.report_error:raise worker.ServiceFailure('service_http_503',http_status=503,retryable=True)
                    return {}
                raise self.error  # First heartbeat fails; native inspection must not run.
        for error,code in [(worker.ServiceFailure('service_http_500',http_status=500,retryable=True),'service_operation_failed'),
                           (worker.ServiceFailure('service_http_403',http_status=403),'worker_service_rejected')]:
            for fail_report in [False,True]:
                with self.subTest(code=code,fail_report=fail_report),tempfile.TemporaryDirectory() as temporary:
                    api=FakeAPI(error,fail_report);out=Path(temporary)/'job'
                    with patch.object(worker,'inspect') as inspect:
                        with self.assertRaises(worker.ServiceFailure) as thrown:worker.run_one(api,out,str(uuid.uuid4()),str(uuid.uuid4()))
                        self.assertIs(thrown.exception,error);inspect.assert_not_called()
                    receipt=json.loads((out/'worker.private.json').read_text())
                    self.assertIn('&code='+code,api.fail_path);self.assertEqual(receipt['failure_code'],code)
                    self.assertEqual(receipt['failure_recorded'],not fail_report)
                    self.assertNotIn('media_decode_failed',receipt['failure_code'])

    def test_real_media_rejections_integrity_and_worker_io_stay_distinct(self):
        cases=[(worker.Rejected('unsupported_or_corrupt_media'),'probe',('media_probe_failed',True)),
               (worker.Rejected('unsupported_or_corrupt_media'),'decode',('media_decode_failed',True)),
               (worker.Rejected('processing_timeout'),'decode',('resource_limit',True)),
               (worker.Rejected('input_hash_or_size_mismatch'),'probe',('input_integrity_error',False)),
               (FileNotFoundError('private executable path'),'probe',('processing_failed',True))]
        for error,stage,expected in cases:self.assertEqual(worker.fenced_failure(error,stage),expected)

    def test_publish_failure_after_fixture_inspection_is_not_decode_failure(self):
        """Orchestration fixture only; the patched inspector does not prove a real decode."""
        payload=b'\x00\x00\x00\x18ftypisomfixture';error=worker.ServiceFailure('service_http_503',http_status=503,retryable=True)
        class FakeAPI:
            fail_path=None
            complete_called=False
            def json(self,method,path,*args,**kwargs):
                if path.endswith('/claim'):
                    return {'attempt_id':str(uuid.uuid4()),'request_id':str(uuid.uuid4()),'lease_epoch':1,'input_ref':'media:'+str(uuid.uuid4()),
                            'adapter_mode':'local-media','input':{'sha256':hashlib.sha256(payload).hexdigest(),'size_bytes':len(payload)}}
                if '/fail?' in path:self.fail_path=path;return {}
                if '/artifacts?' in path:raise error
                if '/complete?' in path:self.complete_called=True
                return {}
            def request(self,*args,**kwargs):return io.BytesIO(payload)
        def fixture_inspector(media,expected,size,input_ref,output,tick):
            value={'fixture_only':True,'decode':{'frames_decoded':1},'metrics':{'process_wall_s':.001}}
            (output/'manifest.json').write_text(json.dumps(value));return value
        with tempfile.TemporaryDirectory() as temporary:
            out=Path(temporary)/'job';api=FakeAPI()
            with patch.object(worker,'inspect',side_effect=fixture_inspector) as inspect:
                with self.assertRaises(worker.ServiceFailure) as caught:worker.run_one(api,out,str(uuid.uuid4()),str(uuid.uuid4()))
                self.assertIs(caught.exception,error);inspect.assert_called_once()
            self.assertIn('&code=service_operation_failed',api.fail_path);self.assertFalse(api.complete_called)
            receipt=json.loads((out/'worker.private.json').read_text())
            self.assertEqual(receipt['failure_code'],'service_operation_failed');self.assertTrue(receipt['failure_recorded'])


if __name__=='__main__':unittest.main()
