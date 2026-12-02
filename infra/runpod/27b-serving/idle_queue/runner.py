"""L40 유휴 시간에 실험 나무 판독 과제를 낮은 우선순위로 보내는 대기열 실행기 (S15P31E109-805).

운영 FP8 27B를 내리지 않는다. 앱 판독 요청이 처리 중이 아니고 마지막 요청 뒤 QUIET 초가 지났을 때만
과제 항목 하나를 vLLM(127.0.0.1:8101)에 priority=10으로 보낸다. 앱 요청은 우선순위 0(기본)이다.
보내는 도중 앱 요청이 들어오면 연결을 끊어 vLLM이 배경 요청을 취소하게 하고, 그 항목은 나중에 다시 보낸다.

과제 폴더 구조(체크포인트):
  <job>/items.jsonl        한 줄에 {"id": ..., "body": {OpenAI chat 요청}}. 실행기는 이 파일을 바꾸지 않는다.
  <job>/results/<id>.json  성공한 항목. 원자적으로 쓰며, 있으면 재시작 때 건너뛴다.
  <job>/failed/<id>.json   MAX_ATTEMPTS번 실패한 항목. 건너뛴다.
  <job>/events.jsonl       양보·실패·완료 기록.
대기열 파일 queue.json: {"jobs": ["<job 폴더>", ...]} 순서대로 처리한다.
<root>/STOP 파일이 있으면 현재 항목을 끊고 종료한다.
vLLM /health가 200이 아니면(793 유휴 학습이 모델을 내린 동안 등) 보내지 않고 기다린다. 이 때문에 끊긴 호출은 실패로 세지 않는다.
"""

import argparse
import hashlib
import http.client
import json
import os
import pathlib
import socket
import threading
import time


UPSTREAM = ("127.0.0.1", 8101)
PRIORITY = 10
QUIET_SECONDS = 120
STALE_SECONDS = 120
POLL_SECONDS = 1.0
MAX_ATTEMPTS = 3
CALL_TIMEOUT = 1800


def now_utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def append_event(job, **event):
    event["utc"] = now_utc()
    with open(job / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")


def safe_name(item_id):
    if not item_id or any(c in item_id for c in "/\\") or item_id.startswith("."):
        raise ValueError(f"항목 id로 파일 이름을 만들 수 없다: {item_id!r}")
    return item_id + ".json"


def app_state(activity_file, quiet, stale, clock=time.time):
    """('busy'|'quiet'|'idle'|'unknown', 설명). idle일 때만 배경 호출을 보낸다."""
    try:
        data = json.loads(pathlib.Path(activity_file).read_text(encoding="utf-8"))
        inflight = int(data["inflight"])
        last = float(data["last_activity"])
        written = float(data["written_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return "unknown", "활동 파일 없음 또는 형식 오류"
    t = clock()
    if t - written > stale:
        return "unknown", f"프록시 활동 기록이 {t - written:.0f}초 동안 갱신되지 않음"
    if inflight > 0:
        return "busy", f"앱 요청 {inflight}건 처리 중"
    if t - last < quiet:
        return "quiet", f"마지막 앱 요청 뒤 {t - last:.0f}초"
    return "idle", "앱 요청 없음"


def model_ready(upstream, timeout=3):
    """vLLM /health가 200이면 True. 793 학습 전환으로 모델이 내려가 있으면 False."""
    conn = http.client.HTTPConnection(*upstream, timeout=timeout)
    try:
        conn.request("GET", "/health")
        return conn.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


class Call(threading.Thread):
    """vLLM에 요청 하나를 보낸다. abort()는 소켓을 닫아 vLLM이 요청을 취소하게 한다."""

    def __init__(self, upstream, body, timeout):
        super().__init__(daemon=True)
        self.data = json.dumps(body, ensure_ascii=False).encode()
        self.conn = http.client.HTTPConnection(*upstream, timeout=timeout)
        self.status = None
        self.raw = b""
        self.error = None

    def run(self):
        try:
            self.conn.request("POST", "/v1/chat/completions", body=self.data,
                              headers={"Content-Type": "application/json"})
            response = self.conn.getresponse()
            self.status = response.status
            self.raw = response.read()
        except (OSError, http.client.HTTPException) as error:
            self.error = f"{type(error).__name__}: {error}"[:300]
        finally:
            self.conn.close()

    def abort(self):
        sock = self.conn.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()  # Windows에서는 shutdown만으로 다른 스레드의 recv가 풀리지 않는다.
            except OSError:
                pass


class Runner:
    def __init__(self, root, activity_file, upstream=UPSTREAM, quiet=QUIET_SECONDS,
                 stale=STALE_SECONDS, poll=POLL_SECONDS, max_attempts=MAX_ATTEMPTS,
                 timeout=CALL_TIMEOUT, priority=PRIORITY, log=print):
        self.root = pathlib.Path(root)
        self.activity_file = activity_file
        self.upstream = upstream
        self.quiet, self.stale, self.poll = quiet, stale, poll
        self.max_attempts, self.timeout, self.priority = max_attempts, timeout, priority
        self.log = log
        self.stats = {"sent": 0, "done": 0, "yields": 0, "failed": 0}
        self.status = {}

    def stopped(self):
        return (self.root / "STOP").exists()

    def write_status(self, **fields):
        self.status.update(fields, updated_utc=now_utc(), stats=self.stats, pid=os.getpid())
        atomic_write(self.root / "status.json",
                     (json.dumps(self.status, ensure_ascii=False, indent=1) + "\n").encode())

    def jobs(self):
        queue = json.loads((self.root / "queue.json").read_text(encoding="utf-8"))
        return [self.root / name for name in queue["jobs"]]

    def pending(self, job):
        done = {p.name for p in (job / "results").glob("*.json")} | {p.name for p in (job / "failed").glob("*.json")}
        lines = (job / "items.jsonl").read_text(encoding="utf-8").splitlines()
        items = [json.loads(line) for line in lines if line.strip()]
        return [item for item in items if safe_name(item["id"]) not in done]

    def wait_idle(self):
        """앱이 쉬는 상태가 될 때까지 기다린다. STOP이면 False."""
        last_reason = None
        while not self.stopped():
            state, reason = app_state(self.activity_file, self.quiet, self.stale)
            if state == "idle" and not model_ready(self.upstream):
                state, reason = "model_down", "모델이 내려가 있음(학습 전환 또는 재기동 중)"
            if state == "idle":
                return True
            if reason != last_reason and state != "quiet":
                self.write_status(state="waiting", reason=reason)
                last_reason = reason
            time.sleep(self.poll)
        return False

    def send(self, job, item):
        """('done'|'yield'|'error'|'stop', 결과)."""
        body = dict(item["body"], priority=self.priority)
        call = Call(self.upstream, body, self.timeout)
        started = time.time()
        call.start()
        while call.is_alive():
            call.join(self.poll)
            if not call.is_alive():
                break
            if self.stopped():
                call.abort()
                call.join(10)
                return "stop", None
            state, reason = app_state(self.activity_file, self.quiet, self.stale)
            if state in ("busy", "unknown"):
                call.abort()
                self.stats["yields"] += 1
                append_event(job, kind="yield", id=item["id"], after_s=round(time.time() - started, 2), reason=reason)
                call.join(10)
                return "yield", None
        elapsed = round(time.time() - started, 2)
        if call.status == 200:
            try:
                response = json.loads(call.raw)
            except ValueError:
                return "error", {"elapsed_s": elapsed, "error": "응답 JSON 해석 실패"}
            return "done", {"elapsed_s": elapsed, "response": response}
        if call.status is None and not model_ready(self.upstream):
            append_event(job, kind="model_down", id=item["id"], after_s=elapsed, error=call.error)
            return "model_down", None
        return "error", {"elapsed_s": elapsed, "status": call.status, "error": call.error,
                         "body_head": call.raw[:300].decode("utf-8", "replace")}

    def run_item(self, job, item):
        attempts = 0
        while attempts < self.max_attempts:
            if not self.wait_idle():
                return "stop"
            self.write_status(state="running", job=job.name, item=item["id"])
            self.stats["sent"] += 1
            outcome, result = self.send(job, item)
            if outcome in ("stop",):
                return outcome
            if outcome in ("yield", "model_down"):
                continue  # 양보와 모델 내려감은 실패 횟수에 넣지 않는다. wait_idle이 다시 기다린다.
            if outcome == "done":
                record = {
                    "id": item["id"], "job": job.name, "finished_utc": now_utc(),
                    "body_sha256": hashlib.sha256(json.dumps(item["body"], ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                    "priority": self.priority, "attempts": attempts + 1, **result,
                }
                atomic_write(job / "results" / safe_name(item["id"]),
                             (json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode())
                self.stats["done"] += 1
                append_event(job, kind="done", id=item["id"], elapsed_s=result["elapsed_s"])
                return "done"
            attempts += 1
            append_event(job, kind="error", id=item["id"], attempt=attempts, **result)
            time.sleep(min(60, 5 * attempts))
        atomic_write(job / "failed" / safe_name(item["id"]),
                     (json.dumps({"id": item["id"], "attempts": attempts, "finished_utc": now_utc()}) + "\n").encode())
        self.stats["failed"] += 1
        return "failed"

    def run(self):
        self.write_status(state="starting")
        for job in self.jobs():
            for item in self.pending(job):
                if self.run_item(job, item) == "stop":
                    self.write_status(state="stopped")
                    return "stopped"
            append_event(job, kind="job_finished")
        self.write_status(state="finished")
        return "finished"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/workspace/robotable-idle")
    parser.add_argument("--activity", default=os.environ.get("APP_ACTIVITY_FILE", "/dev/shm/robotable-app-activity.json"))
    parser.add_argument("--quiet", type=float, default=QUIET_SECONDS)
    args = parser.parse_args()
    result = Runner(args.root, args.activity, quiet=args.quiet).run()
    print(result, flush=True)


if __name__ == "__main__":
    main()
