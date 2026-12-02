"""Expose only the authenticated OpenAI endpoints needed by app-service."""

import hmac
import http.client
import json
import os
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from idle_training import ModelUnavailable, production_coordinator


UPSTREAM = ("127.0.0.1", 8101)
MAX_REQUEST = 64 * 1024 * 1024
KEY = os.environ.get("RUNPOD_PROXY_KEY", "")
# S15P31E109-830: 앱은 RunPod 공개 주소(proxy.runpod.net)를 거쳐 들어온다. 그 주소는 응답이 오래 오지 않으면 연결을 끊는다.
# stream 요청은 응답 머리를 바로 보내고, 27B 대기·첫 글자 전처럼 보낼 것이 없을 때 이 간격마다 SSE 주석을 보낸다.
KEEPALIVE_SECONDS = float(os.environ.get("PROXY_KEEPALIVE_SECONDS", "10"))
KEEPALIVE = b": keepalive\n\n"
# S15P31E109-805: 유휴 대기열 실행기는 이 파일로 앱 판독 요청이 처리 중인지 본다.
ACTIVITY_FILE = os.environ.get("APP_ACTIVITY_FILE", "/dev/shm/robotable-app-activity.json")


class Activity:
    """앱 판독 POST의 처리 중 수와 마지막 변화 시각을 Pod 내부 파일에 남긴다.

    last_activity는 요청 시작·종료에만 바뀌고, written_at은 30초마다 갱신돼 프록시가 살아 있음을 보인다.
    파일 쓰기에 실패해도 앱 요청은 그대로 처리한다. 실행기는 파일이 없거나 written_at이 오래되면 배경 호출을 보내지 않는다.
    """

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.inflight = 0
        self.total = 0
        self.last_activity = time.time()
        self._write()

    def _write(self):
        if not self.path:
            return
        data = json.dumps({"inflight": self.inflight, "total": self.total,
                           "last_activity": self.last_activity,
                           "written_at": time.time(), "pid": os.getpid()}).encode()
        tmp = f"{self.path}.{os.getpid()}.tmp"
        try:
            with open(tmp, "wb") as handle:
                handle.write(data)
            os.replace(tmp, self.path)
        except OSError as error:
            print("activity write failed", type(error).__name__, flush=True)

    def begin(self):
        with self.lock:
            self.inflight += 1
            self.total += 1
            self.last_activity = time.time()
            self._write()

    def end(self):
        with self.lock:
            self.inflight = max(0, self.inflight - 1)
            self.last_activity = time.time()
            self._write()

    def heartbeat(self):
        with self.lock:
            self._write()


ACTIVITY = None
# S15P31E109-793: 학습 전환 조정기. 앱 요청이 오면 학습을 멈추고 27B를 다시 띄운 뒤 전달한다.
COORDINATOR = None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format, *args):
        # Request bodies and bearer tokens must never enter the log.
        print("request", self.command, self.path.split("?", 1)[0], flush=True)

    def authorized(self):
        value = self.headers.get("Authorization", "")
        return bool(KEY) and hmac.compare_digest(value, "Bearer " + KEY)

    def reply(self, code, body=b""):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def forward(self, method, body=None):
        conn = http.client.HTTPConnection(*UPSTREAM, timeout=1800)
        response_started = False
        try:
            headers = {"Content-Type": "application/json"}
            conn.request(method, self.path, body=body, headers=headers)
            response = conn.getresponse()
            self.send_response(response.status)
            response_started = True
            self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            while chunk := response.read(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
        except (OSError, TimeoutError):
            if not response_started:
                self.reply(503, b"model unavailable")
        finally:
            conn.close()

    def do_GET(self):
        if self.path == "/health":
            try:
                conn = http.client.HTTPConnection(*UPSTREAM, timeout=2)
                conn.request("GET", "/health")
                response = conn.getresponse()
                self.reply(200 if response.status == 200 else 503)
                conn.close()
            except (OSError, TimeoutError):
                self.reply(503)
            return
        if self.path != "/v1/models":
            self.reply(404)
        elif not self.authorized():
            self.reply(401)
        else:
            self.forward("GET")

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.reply(404)
            return
        if not self.authorized():
            self.reply(401)
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = 0
        if length < 1 or length > MAX_REQUEST or self.headers.get("Content-Type", "").split(";", 1)[0] != "application/json":
            self.reply(413)
            return
        # 활동 기록을 조정기보다 먼저 올려, 805 실행기가 27B 재기동을 기다리는 동안에도 배경 호출을 보내지 않게 한다.
        activity = ACTIVITY
        if activity:
            activity.begin()
        try:
            body = self.rfile.read(length)
            if _wants_stream(body):
                self.forward_stream(body)
                return
            try:
                COORDINATOR.acquire()
            except ModelUnavailable:
                self.reply(503, b"model unavailable")
                return
            try:
                self.forward("POST", body)
            finally:
                COORDINATOR.release()
        finally:
            if activity:
                activity.end()

    def forward_stream(self, body):
        """stream 요청: 머리를 바로 보내고, 위쪽(조정기·27B)에서 받는 대로 넘기며 빈 시간에는 SSE 주석을 끼운다.

        주석은 SSE 이벤트 경계(빈 줄 뒤)에서만 보낸다. 앱 파서는 data: 아닌 줄을 무시한다.
        위쪽 오류는 이미 200을 보냈으므로 error 이벤트로 바꿔 보낸다(앱은 같은 IOException으로 처리한다).
        """
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.flush()
        chunks = queue.Queue()
        stop = threading.Event()
        threading.Thread(target=_pump_upstream, args=(self.path, body, chunks, stop), daemon=True).start()
        tail = b"\n\n"
        try:
            while True:
                try:
                    item = chunks.get(timeout=KEEPALIVE_SECONDS)
                except queue.Empty:
                    if tail.endswith(b"\n\n"):
                        self.wfile.write(KEEPALIVE)
                        self.wfile.flush()
                    continue
                if item is None:
                    return
                self.wfile.write(item)
                self.wfile.flush()
                tail = (tail + item)[-2:]
        except OSError:
            # 앱이 연결을 닫았다. 위쪽 요청도 끊어 27B가 계산을 멈추게 한다.
            stop.set()


def _wants_stream(body):
    try:
        return json.loads(body).get("stream") is True
    except (ValueError, AttributeError):
        return False


def _error_event(message):
    return b"data: " + json.dumps({"error": {"message": message}}).encode() + b"\n\n"


def _pump_upstream(path, body, chunks, stop):
    """조정기 대기 → 27B 요청 → 받는 대로 chunks에 넣는다. 끝나면 None."""
    try:
        try:
            COORDINATOR.acquire()
        except ModelUnavailable:
            chunks.put(_error_event("model unavailable"))
            return
        try:
            conn = http.client.HTTPConnection(*UPSTREAM, timeout=1800)
            try:
                conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
                response = conn.getresponse()
                if response.status != 200:
                    chunks.put(_error_event(f"model HTTP {response.status}"))
                    return
                while not stop.is_set():
                    piece = response.read1(65536)
                    if not piece:
                        return
                    chunks.put(piece)
            except (OSError, TimeoutError, http.client.HTTPException):
                chunks.put(_error_event("model connection failed"))
            finally:
                conn.close()
        finally:
            COORDINATOR.release()
    finally:
        chunks.put(None)


def _start_quietly(coordinator):
    try:
        coordinator.start()
    except ModelUnavailable as exc:
        # 첫 기동이 실패해도 프록시는 살아 있고, 다음 앱 요청의 acquire()가 다시 띄운다.
        print(f"initial model start failed: {exc}", flush=True)


def _heartbeat(activity, every=30):
    while True:
        time.sleep(every)
        activity.heartbeat()


if __name__ == "__main__":
    if len(KEY) < 32:
        raise SystemExit("RUNPOD_PROXY_KEY must contain at least 32 characters")
    ACTIVITY = Activity(ACTIVITY_FILE)
    threading.Thread(target=_heartbeat, args=(ACTIVITY,), daemon=True).start()
    COORDINATOR = production_coordinator()
    # S15P31E109-820: 27B가 뜨는 몇 분 동안에도 문을 열어 둔다. 그 사이 온 요청은 acquire()가 같은 잠금에서 기다렸다가
    # 준비되면 전달한다(예전에는 기동이 끝날 때까지 8100이 닫혀 있어 앱 요청이 연결 거부로 실패했다).
    server = ThreadingHTTPServer(("0.0.0.0", 8100), Handler)
    threading.Thread(target=_start_quietly, args=(COORDINATOR,), name="model-start", daemon=True).start()
    server.serve_forever()
