"""GPU 없이 대기열 실행기의 양보·체크포인트·실패 경로를 시험한다."""

import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runner  # noqa: E402


class FakeModel(BaseHTTPRequestHandler):
    healthy = True
    delay = 0.0
    fail = False
    seen = []
    aborted = []

    def do_GET(self):
        self.send_response(200 if FakeModel.healthy else 503)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeModel.seen.append(body)
        end = time.time() + FakeModel.delay
        while time.time() < end:
            time.sleep(0.02)
        if FakeModel.fail:
            self.send_response(500)
            self.end_headers()
            return
        data = json.dumps({"choices": [{"message": {"content": "ok " + body["messages"][0]["content"]}}],
                           "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            FakeModel.aborted.append(body)

    def log_message(self, *args):
        pass


def write_activity(path, inflight, last_activity, written_at=None):
    path.write_text(json.dumps({"inflight": inflight, "total": 0, "last_activity": last_activity,
                                "written_at": time.time() if written_at is None else written_at}))


class RunnerTest(unittest.TestCase):
    def setUp(self):
        FakeModel.delay, FakeModel.fail, FakeModel.seen, FakeModel.aborted = 0.0, False, [], []
        FakeModel.healthy = True
        self.model = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        threading.Thread(target=self.model.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.activity = self.root / "activity.json"
        write_activity(self.activity, 0, time.time() - 1000)
        job = self.root / "job-a"
        job.mkdir()
        items = [{"id": f"v{i}__r1", "body": {"model": "m", "messages": [{"role": "user", "content": f"p{i}"}]}}
                 for i in range(3)]
        (job / "items.jsonl").write_text("".join(json.dumps(x) + "\n" for x in items), encoding="utf-8")
        (self.root / "queue.json").write_text(json.dumps({"jobs": ["job-a"]}))
        self.job = job

    def tearDown(self):
        self.model.shutdown()
        self.model.server_close()
        self.tmp.cleanup()

    def make(self, **kw):
        kw.setdefault("quiet", 5)
        return runner.Runner(self.root, self.activity, upstream=self.model.server_address,
                             poll=0.05, timeout=10, log=lambda *a: None, **kw)

    def test_runs_all_items_with_low_priority_and_skips_done_on_restart(self):
        self.assertEqual(self.make().run(), "finished")
        self.assertEqual(sorted(p.name for p in (self.job / "results").glob("*.json")),
                         ["v0__r1.json", "v1__r1.json", "v2__r1.json"])
        self.assertTrue(all(body["priority"] == 10 for body in FakeModel.seen))
        record = json.loads((self.job / "results" / "v1__r1.json").read_text(encoding="utf-8"))
        self.assertEqual(record["response"]["choices"][0]["message"]["content"], "ok p1")
        self.assertNotIn("priority", json.loads((self.job / "items.jsonl").read_text().splitlines()[0])["body"])
        FakeModel.seen = []
        self.assertEqual(self.make().run(), "finished")
        self.assertEqual(FakeModel.seen, [], "체크포인트가 있는 항목을 다시 보내면 안 된다")

    def test_does_not_send_while_app_busy_recent_or_activity_unknown(self):
        for state in ((1, time.time() - 1000, None), (0, time.time(), None), (0, time.time() - 1000, time.time() - 999)):
            write_activity(self.activity, *state)
            run = self.make()
            thread = threading.Thread(target=run.run, daemon=True)
            thread.start()
            time.sleep(0.4)
            self.assertEqual(FakeModel.seen, [], f"앱 상태 {state}에서 배경 호출이 나갔다")
            (self.root / "STOP").write_text("")
            thread.join(3)
            self.assertFalse(thread.is_alive())
            (self.root / "STOP").unlink()
        self.activity.unlink()
        self.assertEqual(runner.app_state(self.activity, 5, 120)[0], "unknown")

    def test_yields_in_flight_call_when_app_request_arrives_then_retries(self):
        FakeModel.delay = 0.6
        run = self.make()
        thread = threading.Thread(target=run.run, daemon=True)
        thread.start()
        deadline = time.time() + 3
        while not FakeModel.seen and time.time() < deadline:
            time.sleep(0.02)
        write_activity(self.activity, 1, time.time())  # 앱 요청 도착
        time.sleep(0.3)
        self.assertFalse((self.job / "results" / "v0__r1.json").exists())
        events = [json.loads(x) for x in (self.job / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(events[0]["kind"], "yield")
        FakeModel.delay = 0.0
        write_activity(self.activity, 0, time.time() - 1000)  # 앱 요청 끝, 충분히 조용함
        thread.join(5)
        self.assertEqual(run.stats["yields"], 1)
        self.assertEqual(len(list((self.job / "results").glob("*.json"))), 3)

    def test_failed_item_is_parked_after_max_attempts(self):
        FakeModel.fail = True
        original = runner.time.sleep
        runner.time.sleep = lambda s: original(min(s, 0.01))
        try:
            self.assertEqual(self.make(max_attempts=2).run(), "finished")
        finally:
            runner.time.sleep = original
        self.assertEqual(len(list((self.job / "failed").glob("*.json"))), 3)
        self.assertFalse((self.job / "results").exists())

    def test_waits_without_failing_while_model_is_down_for_training(self):
        FakeModel.healthy = False
        run = self.make(max_attempts=1)
        thread = threading.Thread(target=run.run, daemon=True)
        thread.start()
        time.sleep(0.4)
        self.assertEqual(FakeModel.seen, [], "모델이 내려간 동안 배경 호출을 보내면 안 된다")
        self.assertEqual(json.loads((self.root / "status.json").read_text(encoding="utf-8"))["state"], "waiting")
        FakeModel.healthy = True
        thread.join(5)
        self.assertEqual(run.stats["failed"], 0)
        self.assertEqual(len(list((self.job / "results").glob("*.json"))), 3)

    def test_call_cut_by_model_shutdown_is_not_counted_as_failure(self):
        model = self.model
        dead = runner.Runner(self.root, self.activity, upstream=("127.0.0.1", 9), poll=0.05, timeout=2,
                             max_attempts=1, log=lambda *a: None)
        job, item = self.job, {"id": "x", "body": {"model": "m", "messages": [{"role": "user", "content": "p"}]}}
        outcome, _ = dead.send(job, item)
        self.assertEqual(outcome, "model_down")
        self.assertFalse((job / "failed").exists())
        self.assertIs(self.model, model)


if __name__ == "__main__":
    unittest.main()
