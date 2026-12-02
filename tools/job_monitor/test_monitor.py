"""monitor.py 시험: 명령 줄 가리기, attach 작업이 끝났을 때의 처리. 표준 라이브러리만 쓴다.
    python -m unittest tools/job_monitor/test_monitor.py   (저장소 루트에서)
"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import monitor  # noqa: E402


class Redact(unittest.TestCase):
    def test_ssh_key_path(self):
        out = monitor.redact('ssh -i C:/Users/SSAFY/Downloads/K15E109T.pem -o BatchMode=yes ubuntu@host "python3 x receive"')
        self.assertNotIn("K15E109T", out)
        self.assertIn("-i …", out)
        self.assertIn("BatchMode=yes", out)

    def test_quoted_key_path(self):
        out = monitor.redact('ssh -i "C:/My Keys/server.pem" host')
        self.assertNotIn("My Keys", out)

    def test_env_and_flags(self):
        out = monitor.redact("K15_KEY=/home/u/a.pem GITLAB_TOKEN=glpat-abc tool --token xyz --password=hunter2 --api-key q")
        for secret in ("a.pem", "glpat-abc", "xyz", "hunter2", " q"):
            self.assertNotIn(secret, out)
        self.assertIn("K15_KEY=…", out)
        self.assertIn("--token …", out)
        self.assertIn("--password=…", out)

    def test_pem_and_key_paths(self):
        out = monitor.redact(r"scp D:\secrets\deploy.pem /etc/ssl/private/site_key.txt ./data/frames.json")
        self.assertNotIn("deploy.pem", out)
        self.assertNotIn("site_key", out)
        self.assertIn("./data/frames.json", out)   # 관계없는 경로는 그대로

    def test_ordinary_command_unchanged(self):
        cmd = "python -I code/gemma_bench.py --video C:/v/clip.mp4 --device cuda --reps 3"
        self.assertEqual(monitor.redact(cmd), cmd)
        self.assertEqual(monitor.redact(None), "")


class FakeProbe:
    def __init__(self, procs):
        self.procs = procs

    def sample(self):
        return {"cpu": 1.0, "ncpu": 4, "mem_used_gb": 1.0, "mem_total_gb": 8.0}, self.procs

    def cmdline(self, pid):
        return "ssh -i /home/u/.ssh/id_key host"


class AttachedJobs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["ROBOTABLE_JOBS_DIR"] = self.tmp.name
        monitor.gpu_info = lambda: (None, {})

    def tearDown(self):
        os.environ.pop("ROBOTABLE_JOBS_DIR", None)
        self.tmp.cleanup()

    def spec(self, name, **kw):
        s = {"id": name, "name": name, "purpose": "p", "owner": "o", "goal": "", "cmd": "bash run.sh K15_KEY=/k.pem",
             "cwd": "/", "pid": 999999, "host": "h", "started": monitor.now_iso(), "state": "running", "exit": None, "ended": None}
        s.update(kw)
        path = os.path.join(self.tmp.name, name + ".json")
        monitor.write_atomic(path, s)
        return path

    def test_attached_job_finishes_with_unknown_exit(self):
        path = self.spec("a", attached=True)
        snap = monitor.snapshot(FakeProbe({}), "PC")
        job = snap["jobs"][0]
        self.assertEqual((job["state"], job["exit"], job["exit_unknown"]), ("done", None, True))
        self.assertEqual(job["cmd"], "bash run.sh K15_KEY=…")
        saved = monitor.read_json(path)
        self.assertEqual(saved["state"], "done")
        self.assertTrue(saved["ended"])
        self.assertNotIn("_path", saved)
        self.assertEqual(saved["cmd"], "bash run.sh K15_KEY=/k.pem")   # 명세 원본은 가리지 않는다

    def test_run_job_without_process_stays_lost(self):
        self.spec("r")
        job = monitor.snapshot(FakeProbe({}), "PC")["jobs"][0]
        self.assertEqual(job["state"], "lost")

    def test_finished_job_hidden_after_keep_window(self):
        old = (datetime.now(timezone.utc) - timedelta(seconds=monitor.KEEP_DONE_S + 60)).isoformat(timespec="seconds")
        self.spec("old", attached=True, state="done", exit_unknown=True, ended=old)
        self.assertEqual(monitor.snapshot(FakeProbe({}), "PC")["jobs"], [])

    def test_running_attached_job_counts_children_and_others_are_redacted(self):
        self.spec("live", attached=True, pid=10)
        procs = {10: {"name": "bash", "ppid": 1, "cpu": 2.0, "rss_mb": 10.0},
                 11: {"name": "python", "ppid": 10, "cpu": 30.0, "rss_mb": 100.0},
                 20: {"name": "ssh", "ppid": 1, "cpu": 5.0, "rss_mb": 5.0}}
        snap = monitor.snapshot(FakeProbe(procs), "PC")
        job = snap["jobs"][0]
        self.assertEqual((job["state"], job["procs"], job["cpu"]), ("running", 2, 32.0))
        self.assertEqual([o["pid"] for o in snap["others"]], [20])
        self.assertEqual(snap["others"][0]["cmd"], "ssh -i … host")


if __name__ == "__main__":
    unittest.main()
