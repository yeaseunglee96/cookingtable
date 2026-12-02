import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from idle_training import PodCoordinator


MODEL = """import http.server
import sys
class H(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  self.send_response(200); self.end_headers(); self.wfile.write(b'ok')
 def log_message(self,*a): pass
http.server.HTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()
"""

TRAIN = """import pathlib
import signal
import sys
import time
pathlib.Path(sys.argv[1]).write_text('started')
def stop(*args):
 pathlib.Path(sys.argv[2]).write_text('checkpoint')
 raise SystemExit(0)
signal.signal(signal.SIGTERM,stop)
while True: time.sleep(.1)
"""


class CoordinatorTest(unittest.TestCase):
    def test_request_arriving_during_model_shutdown_skips_training(self):
        class FakeProcess:
            def __init__(self):
                self.returncode = None

            def poll(self):
                return self.returncode

        with tempfile.TemporaryDirectory() as tmp:
            coordinator = PodCoordinator(["model"], ["train"], idle_seconds=0,
                                         checkpoint_ack=Path(tmp) / "ack", log_dir=tmp,
                                         probe=lambda: coordinator.model is not None and coordinator.model.poll() is None)
            stopping = threading.Event()
            may_stop = threading.Event()
            launched = []

            def launch(command, name):
                launched.append(name)
                return FakeProcess()

            def stop(process, name):
                if name == "vllm":
                    stopping.set()
                    self.assertTrue(may_stop.wait(3))
                process.returncode = 0
                return "graceful"

            coordinator._launch = launch
            coordinator._stop = stop
            try:
                coordinator.start()
                self.assertTrue(stopping.wait(3))
                request = threading.Thread(target=coordinator.acquire)
                request.start()
                deadline = time.monotonic() + 3
                while coordinator.pending == 0 and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(coordinator.pending, 1)
                may_stop.set()
                request.join(3)
                self.assertFalse(request.is_alive())
                self.assertEqual(launched, ["vllm", "vllm"])
                self.assertIsNone(coordinator.training)
                coordinator.release()
            finally:
                coordinator.closed = True
                may_stop.set()

    def test_request_owns_gpu_and_training_does_not_restart_while_active(self):
        class FakeProcess:
            def __init__(self):
                self.returncode = None

            def poll(self):
                return self.returncode

        with tempfile.TemporaryDirectory() as tmp:
            ack = Path(tmp) / "ack"
            coordinator = PodCoordinator(["model"], ["train"], idle_seconds=0,
                                         checkpoint_ack=ack, log_dir=tmp,
                                         probe=lambda: coordinator.model is not None and coordinator.model.poll() is None)
            events = []

            def launch(command, name):
                events.append("start " + name)
                return FakeProcess()

            def stop(process, name):
                events.append("stop " + name)
                process.returncode = 0
                if name == "training":
                    ack.write_text("saved")
                return "graceful"

            coordinator._launch = launch
            coordinator._stop = stop
            try:
                coordinator.start()
                deadline = time.monotonic() + 3
                while coordinator.training is None and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertIsNotNone(coordinator.training)
                coordinator.acquire()
                self.assertEqual(events[:4], ["start vllm", "stop vllm", "start training", "stop training"])
                self.assertEqual(events[4], "start vllm")
                self.assertFalse(coordinator.train_failed)
                time.sleep(1.1)
                self.assertIsNone(coordinator.training)
                coordinator.release()
            finally:
                coordinator.closed = True

    @unittest.skipIf(os.name == "nt", "POSIX SIGTERM checkpoint semantics require Linux")
    def test_idle_train_yields_to_request_and_preserves_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            started = Path(tmp) / "started"
            checkpoint = Path(tmp) / "checkpoint"
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            coordinator = PodCoordinator(
                [sys.executable, "-u", "-c", MODEL, str(port)],
                [sys.executable, "-u", "-c", TRAIN, str(started), str(checkpoint)],
                idle_seconds=.1, startup_seconds=5, stop_seconds=3,
                health_url=f"http://127.0.0.1:{port}/health", log_dir=tmp,
                checkpoint_ack=checkpoint)
            try:
                coordinator.start()
                deadline = time.monotonic() + 5
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertTrue(started.exists(), "idle training did not start")
                coordinator.acquire()
                self.assertEqual(coordinator.active, 1)
                self.assertTrue(checkpoint.exists(), "training did not save before model restart")
                self.assertEqual(coordinator.last_training_exit, "graceful")
                self.assertFalse(coordinator.train_failed)
                self.assertTrue(coordinator.probe())
                time.sleep(.3)
                self.assertIsNone(coordinator.training, "training restarted during an active request")
                coordinator.release()
            finally:
                coordinator.closed = True
                with coordinator.lock:
                    coordinator._stop(coordinator.training, "training")
                    coordinator._stop(coordinator.model, "vllm")

class ProductionArgsTest(unittest.TestCase):
    def test_extra_vllm_args_are_appended_and_validated(self):
        # S15P31E109-820: 반복 예측 같은 추가 옵션은 VLLM_EXTRA_ARGS_JSON으로 켠다.
        from unittest import mock
        from idle_training import production_coordinator
        with mock.patch.dict(os.environ, {"VLLM_EXTRA_ARGS_JSON": '["--speculative-config", "{\\"method\\":\\"ngram\\"}"]'}, clear=False):
            os.environ.pop("IDLE_TRAIN_ENABLED", None)
            command = production_coordinator().model_command
        self.assertEqual(command[-2:], ["--speculative-config", '{"method":"ngram"}'])
        self.assertIn("--scheduling-policy", command)
        with mock.patch.dict(os.environ, {"VLLM_EXTRA_ARGS_JSON": '"--bad"'}):
            with self.assertRaises(ValueError):
                production_coordinator()
        with mock.patch.dict(os.environ, {"VLLM_EXTRA_ARGS_JSON": ""}):
            self.assertEqual(production_coordinator().model_command[-1], "priority")


if __name__ == "__main__":
    unittest.main()
