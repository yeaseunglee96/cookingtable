"""collect_server.py 단위 시험. 네트워크·DB 없이 계산 부분만 본다.

    python -m unittest tools/server_monitor/test_collect_server.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_server as cs  # noqa: E402

UTC = dt.timezone.utc


class CpuTest(unittest.TestCase):
    def test_percent_and_steal(self):
        prev = {"busy": 100, "idle": 800, "steal": 0}
        cur = {"busy": 150, "idle": 840, "steal": 10}
        self.assertEqual(cs.cpu_percent(prev, cur), (50.0, 10.0))

    def test_no_time_passed(self):
        same = {"busy": 1, "idle": 1, "steal": 0}
        self.assertEqual(cs.cpu_percent(same, same), (None, None))

    def test_reads_proc_stat_format(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("cpu  10 2 3 100 5 1 1 7 0 0\ncpu0 1 1 1 1 1 1 1 1 0 0\n")
        try:
            self.assertEqual(cs.cpu_times(f.name), {"busy": 17, "idle": 105, "steal": 7})
        finally:
            os.unlink(f.name)


class BillingTest(unittest.TestCase):
    def rec(self, start, amount):
        s = dt.datetime.fromisoformat(start).replace(tzinfo=UTC)
        return {"startTime": cs.iso(s), "endTime": cs.iso(s + dt.timedelta(hours=1)), "totalAmount": amount}

    def test_today_and_week_use_korea_time(self):
        # 2026-11-16(월) 13:00 KST = 04:00 UTC. 오늘 0시 KST = 11-15 15:00 UTC, 이번 주 시작도 같다(월요일)
        now = dt.datetime(2026, 11, 16, 4, 0, tzinfo=UTC)
        out = cs.billing_sums([self.rec("2026-11-15T14:00:00", 1.0), self.rec("2026-11-15T15:00:00", 2.0),
                               self.rec("2026-11-16T03:00:00", 0.5)], now)
        self.assertEqual(out["usd_today"], 2.5)
        self.assertEqual(out["usd_week"], 2.5)
        self.assertEqual(out["through"], "2026-11-16T04:00:00Z")

    def test_week_includes_earlier_days(self):
        now = dt.datetime(2026, 11, 18, 4, 0, tzinfo=UTC)  # 수요일
        out = cs.billing_sums([self.rec("2026-11-15T14:00:00", 1.0), self.rec("2026-11-16T01:00:00", 2.0),
                               self.rec("2026-11-18T01:00:00", 3.0)], now)
        self.assertEqual((out["usd_today"], out["usd_week"]), (3.0, 5.0))


class PodTest(unittest.TestCase):
    def test_reader_pod_from_url(self):
        self.assertEqual(cs.reader_pod_id("https://951vod1cvx4yo1-8100.proxy.runpod.net/v1"), "951vod1cvx4yo1")
        self.assertIsNone(cs.reader_pod_id("http://127.0.0.1:8100/v1"))
        self.assertIsNone(cs.reader_pod_id(None))

    def test_summary_marks_reader_and_skips_stopped(self):
        now = dt.datetime(2026, 11, 16, 4, 0, tzinfo=UTC)
        raw = [
            {"id": "a", "name": "exp", "status": "RUNNING", "startedAt": "2026-11-16T02:00:00Z", "cost": 2.0, "gpu": {"id": "A100", "count": 1}},
            {"id": "r", "name": "reader", "status": "RUNNING", "startedAt": "2026-11-16T03:00:00Z", "cost": 0.82, "gpu": {"id": "L40", "count": 1}},
            {"id": "s", "name": "off", "status": "EXITED", "cost": 1.0},
        ]
        out = cs.summarize_pods(raw, now, "r")
        self.assertEqual([p["id"] for p in out["pods"]], ["r", "a"])
        self.assertTrue(out["pods"][0]["reader"])
        self.assertEqual(out["pods"][0]["elapsed_s"], 3600)
        self.assertEqual(out["pods"][0]["usd_so_far"], 0.82)
        self.assertEqual(out["usd_per_hour"], 2.82)
        self.assertFalse(out["cost_unknown"])

    def test_reader_model_path_only_from_env(self):
        # S15P31E109-871: 판독 Pod의 가중치 경로만 옮기고 키 같은 다른 환경 변수는 옮기지 않는다
        now = dt.datetime(2026, 11, 17, 4, 0, tzinfo=UTC)
        raw = [
            {"id": "r", "status": "RUNNING", "startedAt": "2026-11-17T03:00:00Z", "cost": 0.82, "gpu": {"id": "L40"},
             "env": {"VLLM_MODEL_PATH": "/workspace/hf-871/model_fp8", "RUNPOD_PROXY_KEY": "secret"}},
            {"id": "a", "status": "RUNNING", "startedAt": "2026-11-17T02:00:00Z", "cost": 2.0, "gpu": {"id": "A100"},
             "env": {"VLLM_MODEL_PATH": "/x"}},
        ]
        out = cs.summarize_pods(raw, now, "r")
        self.assertEqual(out["pods"][0]["model_path"], "/workspace/hf-871/model_fp8")
        self.assertNotIn("model_path", out["pods"][1])
        self.assertNotIn("secret", repr(out))

    def test_no_key_shows_reason(self):
        c = cs.Collector(os.devnull, os.devnull)
        c.key = None
        pods, billing = c.runpod(dt.datetime.now(UTC))
        self.assertEqual(pods["state"], "error")
        self.assertIn("키가 없음", billing["error"])

    def test_probe_without_url(self):
        self.assertEqual(cs.probe_reader(None)["state"], "error")


class ProcessingTest(unittest.TestCase):
    def test_new_path_failures_are_counted(self):
        svc = {"by_state": {"succeeded": 16, "failed": 12, "queued": 1, "running": 1}, "failed_by_code": {"recipe_process_uncertain": 12}}
        app = {"legacy": {"ok": 0, "empty": 0, "unread": 3, "running": 0}, "speed": {"n": 0}}
        out = cs.combine_processing(svc, app)
        self.assertEqual((out["running"], out["succeeded"], out["failed"]), (2, 16, 15))

    def test_section_hides_unexpected_error_text(self):
        def boom():
            raise ValueError("secret detail")
        out = cs.section(boom)
        self.assertEqual(out["state"], "error")
        self.assertNotIn("secret", out["error"])


class GpuTest(unittest.TestCase):
    def test_summary_names_bandwidth_not_vram(self):
        now = dt.datetime(2026, 11, 16, 4, 35, tzinfo=UTC)
        data = {"pod": {"latestTelemetry": {"time": "2026-11-16T04:34:18.000Z", "averageGpuMetrics": {
            "percentUtilization": 87, "memoryUtilization": 41, "temperatureCelcius": 61, "powerWatts": 250}}}}
        out = cs.summarize_gpu(data, now)
        self.assertEqual((out["util_pct"], out["mem_bw_pct"], out["temp_c"], out["power_w"], out["age_s"]), (87, 41, 61, 250, 42))
        self.assertNotIn("vram", json.dumps(out))

    def test_missing_telemetry_is_a_reason_not_zero(self):
        with self.assertRaises(cs.ReadFailed):
            cs.summarize_gpu({"pod": {"latestTelemetry": None}}, dt.datetime.now(UTC))
        with self.assertRaises(cs.ReadFailed):
            cs.read_gpu("k", None, dt.datetime.now(UTC))


class HistoryTest(unittest.TestCase):
    def test_gpu_and_host_samples_average_separately(self):
        with tempfile.TemporaryDirectory() as d:
            h = cs.History(os.path.join(d, "h.json"))
            t0 = dt.datetime(2026, 11, 16, 4, 0, tzinfo=UTC)
            h.add(t0, {"cpu": 10})
            h.add(t0, {"gpu": 80, "gpu_mem_bw": 30})
            h.add(t0 + dt.timedelta(seconds=30), {"cpu": 30})
            h.add(t0 + dt.timedelta(minutes=5), {"cpu": 1})
            self.assertEqual(h.points[0]["cpu"], 20.0)
            self.assertEqual(h.points[0]["gpu"], 80.0)
            self.assertEqual(h.points[0]["gpu_max"], 80)


    def test_five_minute_average_and_persist(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.json")
            h = cs.History(path)
            t0 = dt.datetime(2026, 11, 16, 4, 0, tzinfo=UTC)
            h.add(t0, {"cpu": 10, "mem": 40})
            h.add(t0 + dt.timedelta(seconds=30), {"cpu": 30, "mem": 50})
            h.add(t0 + dt.timedelta(minutes=5), {"cpu": 90, "mem": 60})  # 새 칸 → 앞 칸이 닫힌다
            self.assertEqual(h.points, [{"t": "2026-11-16T04:00:00Z", "cpu": 20.0, "mem": 45.0, "cpu_max": 30}])
            again = cs.History(path)
            self.assertEqual(again.points, h.points)
            self.assertEqual(again.recent(t0 + dt.timedelta(hours=25)), [])




class PodGpuTest(unittest.TestCase):
    """S15P31E109-933: Pod가 직접 보낸 VRAM을 GPU 칸에 합친다."""

    def _file(self, d, obj):
        p = os.path.join(d, "pod_gpu.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        return p

    def test_fresh_pod_value_adds_vram_to_runpod_gpu(self):
        now = dt.datetime(2026, 11, 17, 3, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as d:
            pod = cs.read_pod_gpu(self._file(d, {"vram_used_gib": 42.1, "vram_total_gib": 45.0, "received_at": now.timestamp() - 10}), now)
        out = cs.merge_pod_gpu({"state": "ok", "util_pct": 3, "mem_bw_pct": 0}, pod)
        self.assertEqual((out["vram_used_gib"], out["vram_total_gib"], out["vram_age_s"], out["util_pct"]), (42.1, 45.0, 10, 3))

    def test_stale_or_missing_pod_value_is_ignored(self):
        now = dt.datetime(2026, 11, 17, 3, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(cs.read_pod_gpu(self._file(d, {"vram_used_gib": 1, "vram_total_gib": 2, "received_at": now.timestamp() - 600}), now))
            self.assertIsNone(cs.read_pod_gpu(os.path.join(d, "none.json"), now))
        gpu = {"state": "error", "error": "x"}
        self.assertIs(cs.merge_pod_gpu(gpu, None), gpu)

    def test_pod_value_alone_fills_gpu_when_runpod_fails(self):
        now = dt.datetime(2026, 11, 17, 3, 0, tzinfo=UTC)
        pod = {"vram_used_gib": 40.0, "vram_total_gib": 45.0, "util_pct": 7.0, "received_at": now.timestamp() - 5, "age_s": 5}
        out = cs.merge_pod_gpu({"state": "error", "error": "x"}, pod)
        self.assertEqual((out["state"], out["util_pct"], out["source"], out["vram_used_gib"]), ("ok", 7.0, "pod", 40.0))


if __name__ == "__main__":
    unittest.main()
