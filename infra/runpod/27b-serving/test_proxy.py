import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import proxy


class FakeModel(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        self.rfile.read(length)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b'data: {"model":"Qwen/Qwen3.5-27B-FP8"}\n\ndata: [DONE]\n\n')

    def log_message(self, *args):
        pass


class ProxyTest(unittest.TestCase):
    def setUp(self):
        proxy.KEY = "k" * 40
        class ReadyCoordinator:
            def acquire(self):
                pass

            def release(self):
                pass

        proxy.COORDINATOR = ReadyCoordinator()
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        proxy.UPSTREAM = self.model.server_address
        self.front = ThreadingHTTPServer(("127.0.0.1", 0), proxy.Handler)
        for server in (self.model, self.front):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.front.shutdown()
        self.model.shutdown()
        self.front.server_close()
        self.model.server_close()

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(*self.front.server_address, timeout=3)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        result = (response.status, response.read())
        conn.close()
        return result

    def test_only_authorized_chat_endpoint_is_forwarded(self):
        body = b'{"messages":[]}'
        headers = {"Content-Type": "application/json"}
        self.assertEqual(self.request("POST", "/v1/chat/completions", body, headers)[0], 401)
        headers["Authorization"] = "Bearer " + proxy.KEY
        status, content = self.request("POST", "/v1/chat/completions", body, headers)
        self.assertEqual(status, 200)
        self.assertIn(b"[DONE]", content)
        self.assertEqual(self.request("POST", "/invocations", body, headers)[0], 404)
        self.assertEqual(self.request("GET", "/v1/models")[0], 401)
        self.assertEqual(self.request("GET", "/health")[0], 200)

    def test_app_post_is_recorded_for_idle_queue(self):
        # S15P31E109-805: 유휴 대기열 실행기가 읽는 활동 파일
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "activity.json")
            proxy.ACTIVITY = proxy.Activity(path)
            try:
                first = json.load(open(path))
                self.assertEqual((first["inflight"], first["total"]), (0, 0))
                headers = {"Content-Type": "application/json", "Authorization": "Bearer " + proxy.KEY}
                self.assertEqual(self.request("POST", "/v1/chat/completions", b'{"messages":[]}', headers)[0], 200)
                self.assertEqual(self.request("POST", "/v1/chat/completions", b'{}', {"Content-Type": "application/json"})[0], 401)
                after = json.load(open(path))
                self.assertEqual((after["inflight"], after["total"]), (0, 1), "인증된 POST만 센다")
                self.assertGreaterEqual(after["last_activity"], first["last_activity"])
            finally:
                proxy.ACTIVITY = None

    def test_request_during_model_start_is_held_then_forwarded(self):
        # S15P31E109-820: 27B가 뜨는 동안 온 앱 요청은 거부되지 않고 기다렸다가 전달된다.
        import time
        from idle_training import PodCoordinator

        class Starting:
            pid = 0
            returncode = None
            def poll(self):
                return None

        launched = []
        ready_at = time.monotonic() + 0.8
        coordinator = PodCoordinator(["vllm"], probe=lambda: bool(launched) and time.monotonic() >= ready_at,
                                     popen=lambda *a, **k: launched.append(1) or Starting())
        proxy.COORDINATOR = coordinator
        starter = threading.Thread(target=proxy._start_quietly, args=(coordinator,))
        starter.start()
        time.sleep(0.1)
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + proxy.KEY}
        t0 = time.monotonic()
        status, _ = self.request("POST", "/v1/chat/completions", b'{"messages":[]}', headers)
        waited = time.monotonic() - t0
        starter.join(3)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(waited, 0.5, "준비 전에 전달하면 안 된다")
        self.assertEqual(len(launched), 1, "기동 중 요청이 27B를 두 번 띄우면 안 된다")

class StreamModel(BaseHTTPRequestHandler):
    """S15P31E109-830: 첫 글자 전 지연·이벤트 중간 멈춤·오류를 흉내 내는 위쪽 모델."""
    delay = 0.0
    split_pause = 0.0
    status = 200

    def do_POST(self):
        import time
        self.rfile.read(int(self.headers["Content-Length"]))
        time.sleep(self.delay)
        self.send_response(self.status)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if self.status != 200:
            self.wfile.write(b"bad")
            return
        self.wfile.write(b'data: {"model":"m","choices":[{"index":0,"delta":{"content":"ab')
        self.wfile.flush()
        time.sleep(self.split_pause)
        self.wfile.write(b'c"}}]}\n\ndata: {"model":"m","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
                         b'data: {"model":"m","choices":[],"usage":{"prompt_tokens":3,"completion_tokens":1}}\n\ndata: [DONE]\n\n')

    def log_message(self, *args):
        pass


class StreamProxyTest(unittest.TestCase):
    STREAM = b'{"stream":true,"messages":[]}'

    def setUp(self):
        proxy.KEY = "k" * 40
        proxy.KEEPALIVE_SECONDS = 0.2
        self.waits = 0.0

        class Coordinator:
            def __init__(inner):
                inner.released = 0

            def acquire(inner):
                import time
                time.sleep(self.waits)

            def release(inner):
                inner.released += 1

        self.coordinator = Coordinator()
        proxy.COORDINATOR = self.coordinator
        StreamModel.delay, StreamModel.split_pause, StreamModel.status = 0.0, 0.0, 200
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), StreamModel)
        proxy.UPSTREAM = self.model.server_address
        self.front = ThreadingHTTPServer(("127.0.0.1", 0), proxy.Handler)
        for server in (self.model, self.front):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def tearDown(self):
        proxy.KEEPALIVE_SECONDS = 10.0
        for server in (self.front, self.model):
            server.shutdown()
            server.server_close()

    def post(self):
        conn = http.client.HTTPConnection(*self.front.server_address, timeout=10)
        conn.request("POST", "/v1/chat/completions", body=self.STREAM,
                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + proxy.KEY})
        response = conn.getresponse()
        result = (response.status, response.getheader("Content-Type"), response.read())
        conn.close()
        return result

    def test_keepalive_before_first_token_and_body_intact(self):
        StreamModel.delay = 1.0
        status, kind, body = self.post()
        self.assertEqual((status, kind), (200, "text/event-stream"))
        self.assertTrue(body.startswith(proxy.KEEPALIVE), "첫 글자 전에 신호가 먼저 가야 한다")
        self.assertGreaterEqual(body.count(proxy.KEEPALIVE), 3)
        events = [e for e in body.replace(proxy.KEEPALIVE, b"").split(b"\n\n") if e]
        self.assertEqual(events[-1], b"data: [DONE]")
        self.assertIn(b'"content":"abc"', events[0])
        self.assertEqual(self.coordinator.released, 1)

    def test_keepalive_never_splits_an_event(self):
        StreamModel.split_pause = 0.8
        _, _, body = self.post()
        self.assertIn(b'"content":"abc"}}]}\n\n', body, "이벤트 중간에 신호를 끼우면 안 된다")

    def test_waiting_for_model_restart_sends_keepalive(self):
        self.waits = 0.8
        _, _, body = self.post()
        self.assertTrue(body.startswith(proxy.KEEPALIVE))
        self.assertTrue(body.rstrip().endswith(b"data: [DONE]"))

    def test_upstream_error_becomes_stream_error_event(self):
        StreamModel.status = 500
        status, _, body = self.post()
        self.assertEqual(status, 200)
        self.assertIn(b'data: {"error": {"message": "model HTTP 500"}}', body)


if __name__ == "__main__":
    unittest.main()
