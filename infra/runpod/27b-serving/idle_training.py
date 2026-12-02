"""Single-GPU request arbiter. Training is opt-in until a resumable job is proven."""

import json
import os
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path


class ModelUnavailable(RuntimeError):
    pass


class PodCoordinator:
    def __init__(self, model_command, train_command=None, *, idle_seconds=600,
                 startup_seconds=900, stop_seconds=30, health_url="http://127.0.0.1:8101/health",
                 log_dir="/workspace/robotable-27b", checkpoint_ack=None,
                 probe=None, popen=None, clock=None):
        self.model_command = model_command
        self.train_command = train_command
        self.idle_seconds = idle_seconds
        self.startup_seconds = startup_seconds
        self.stop_seconds = stop_seconds
        self.health_url = health_url
        self.log_dir = Path(log_dir)
        self.checkpoint_ack = Path(checkpoint_ack) if checkpoint_ack else None
        self.probe = probe or self._probe
        self.popen = popen or subprocess.Popen
        self.clock = clock or time.monotonic
        self.lock = threading.RLock()
        self.pending_lock = threading.Lock()
        self.pending = 0
        self.model = None
        self.training = None
        self.active = 0
        self.last_request = self.clock()
        self.last_training_exit = None
        self.train_finished = False
        self.train_failed = False
        self.closed = False

    def _probe(self):
        try:
            with urllib.request.urlopen(self.health_url, timeout=2) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False

    def _launch(self, command, name):
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log = open(self.log_dir / f"{name}.log", "ab", buffering=0)
        try:
            return self.popen(command, stdout=log, stderr=subprocess.STDOUT,
                              start_new_session=True)
        finally:
            log.close()

    def _stop(self, process, name):
        if process is None or process.poll() is not None:
            return "exited"
        try:
            if hasattr(os, "killpg"):
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
            process.wait(timeout=self.stop_seconds)
            return "graceful"
        except subprocess.TimeoutExpired:
            if hasattr(os, "killpg"):
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait(timeout=10)
            print(f"{name}: forced kill; checkpoint may be incomplete", flush=True)
            return "forced"
        except ProcessLookupError:
            return "exited"

    def _start_model(self):
        if self.model is not None and self.model.poll() is None and self.probe():
            return
        if self.probe():
            raise ModelUnavailable("model port is occupied by an unmanaged process")
        self.model = self._launch(self.model_command, "vllm")
        deadline = self.clock() + self.startup_seconds
        while self.clock() < deadline:
            if self.model.poll() is not None:
                raise ModelUnavailable("27B process exited before readiness")
            if self.probe():
                return
            time.sleep(1)
        self._stop(self.model, "vllm")
        raise ModelUnavailable("27B readiness timed out")

    def start(self):
        with self.lock:
            self._start_model()
        if self.train_command:
            threading.Thread(target=self._idle_loop, name="idle-training", daemon=True).start()

    def acquire(self):
        """Reserve the GPU for one HTTP request before reading its body."""
        with self.pending_lock:
            self.pending += 1
        try:
            with self.lock:
                self.last_request = self.clock()
                if self.training is not None:
                    if self.training.poll() is None:
                        old_ack = self.checkpoint_ack.stat().st_mtime_ns if self.checkpoint_ack and self.checkpoint_ack.exists() else None
                        self.last_training_exit = self._stop(self.training, "training")
                        new_ack = self.checkpoint_ack.stat().st_mtime_ns if self.checkpoint_ack and self.checkpoint_ack.exists() else None
                        if (self.last_training_exit != "graceful" or self.training.returncode != 0
                                or (self.checkpoint_ack and (new_ack is None or new_ack == old_ack))):
                            self.train_failed = True
                            print("training checkpoint not acknowledged; automatic resume disabled", flush=True)
                    else:
                        self.train_finished = self.training.returncode == 0
                        self.train_failed = not self.train_finished
                    self.training = None
                self._start_model()
                self.active += 1
        finally:
            with self.pending_lock:
                self.pending -= 1

    def release(self):
        with self.lock:
            self.active -= 1
            self.last_request = self.clock()

    def _idle_loop(self):
        while not self.closed:
            time.sleep(1)
            with self.lock:
                with self.pending_lock:
                    has_pending = self.pending > 0
                if self.active or has_pending or self.train_finished or self.train_failed or self.clock() - self.last_request < self.idle_seconds:
                    continue
                if self.training is not None:
                    if self.training.poll() is None:
                        continue
                    self.train_finished = self.training.returncode == 0
                    self.train_failed = not self.train_finished
                    self.training = None
                    self.last_request = self.clock()
                    try:
                        self._start_model()
                    except ModelUnavailable as exc:
                        print(f"model restart failed: {exc}", flush=True)
                    continue
                if self.model is None or self.model.poll() is not None:
                    continue
                self._stop(self.model, "vllm")
                deadline = self.clock() + 30
                while self.probe() and self.clock() < deadline:
                    time.sleep(.2)
                if self.probe():
                    self.train_failed = True
                    print("model still answers after stop; idle training disabled", flush=True)
                    continue
                self.model = None
                with self.pending_lock:
                    has_pending = self.pending > 0
                if has_pending:
                    self.last_request = self.clock()
                    try:
                        self._start_model()
                    except ModelUnavailable as exc:
                        print(f"model restart failed: {exc}", flush=True)
                    continue
                try:
                    self.training = self._launch(self.train_command, "training")
                except OSError as exc:
                    print(f"training launch failed: {exc}", flush=True)
                    self.train_failed = True
                    self.last_request = self.clock()
                    try:
                        self._start_model()
                    except ModelUnavailable as model_exc:
                        print(f"model restart failed: {model_exc}", flush=True)


def production_coordinator():
    model = ["vllm", "serve", "Qwen/Qwen3.5-27B-FP8", "--host", "127.0.0.1",
             "--port", "8101", "--served-model-name", "Qwen/Qwen3.5-27B-FP8",
             "--max-model-len", os.getenv("MAX_MODEL_LEN", "114688"),
             "--limit-mm-per-prompt", '{"image":40}', "--gpu-memory-utilization",
             os.getenv("GPU_MEMORY_UTILIZATION", "0.94"), "--max-num-seqs", "4",
             "--generation-config", "vllm",
             # S15P31E109-805: 앱 요청(우선순위 0)이 유휴 대기열의 배경 호출(10)보다 먼저 처리된다.
             "--scheduling-policy", os.getenv("SCHEDULING_POLICY", "priority")]
    # S15P31E109-820: 반복 예측 같은 추가 옵션을 코드 수정 없이 켠다. 예) ["--speculative-config", "{...}"]
    extra = os.getenv("VLLM_EXTRA_ARGS_JSON", "")
    if extra:
        extra_args = json.loads(extra)
        if not isinstance(extra_args, list) or not all(isinstance(x, str) and x for x in extra_args):
            raise ValueError("VLLM_EXTRA_ARGS_JSON must be a string array")
        model += extra_args
    train = None
    if os.getenv("IDLE_TRAIN_ENABLED") == "true":
        candidate = json.loads(os.environ["IDLE_TRAIN_ARGV_JSON"])
        if not isinstance(candidate, list) or not candidate or not all(isinstance(x, str) and x for x in candidate):
            raise ValueError("IDLE_TRAIN_ARGV_JSON must be a nonempty string array")
        train = candidate
        if not os.getenv("IDLE_TRAIN_CHECKPOINT_ACK"):
            raise ValueError("IDLE_TRAIN_CHECKPOINT_ACK is required for resumable training")
    return PodCoordinator(model, train, idle_seconds=int(os.getenv("IDLE_TRAIN_AFTER_SECONDS", "600")),
                          stop_seconds=int(os.getenv("TRAIN_STOP_GRACE_SECONDS", "30")),
                          checkpoint_ack=os.getenv("IDLE_TRAIN_CHECKPOINT_ACK"))
