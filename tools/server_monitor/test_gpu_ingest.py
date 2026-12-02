"""gpu_ingest.py와 Pod 쪽 gpu_reporter.py의 값 처리 시험(S15P31E109-933). 네트워크·GPU 없이 돈다.

    python -m unittest tools/server_monitor/test_gpu_ingest.py
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "infra" / "runpod" / "27b-serving"))
import gpu_ingest as gi  # noqa: E402
import gpu_reporter as gr  # noqa: E402


class IngestTest(unittest.TestCase):
    def test_keeps_valid_values_and_drops_out_of_range(self):
        out = gi.clean({"vram_used_gib": 42.5, "vram_total_gib": 45.0, "util_pct": 140, "temp_c": 55, "pod_id": "951vod1cvx4yo1",
                        "measured_at": 1000, "extra": "x"}, 1010)
        self.assertEqual(out["vram_used_gib"], 42.5)
        self.assertNotIn("util_pct", out)  # 100 넘는 값은 버림
        self.assertNotIn("extra", out)
        self.assertEqual((out["measured_at"], out["received_at"], out["pod_id"]), (1000, 1010, "951vod1cvx4yo1"))

    def test_rejects_missing_or_impossible_vram(self):
        for body in ({"vram_total_gib": 45}, {"vram_used_gib": 50, "vram_total_gib": 45}, {"vram_used_gib": True, "vram_total_gib": 45}, [1]):
            with self.assertRaises(ValueError):
                gi.clean(body, 0)


class ReporterTest(unittest.TestCase):
    def test_parse_nvidia_smi_line(self):
        out = gr.parse_smi("43520, 46068, 3, 41, 82.15, NVIDIA L40\n")
        self.assertEqual((out["vram_used_gib"], out["vram_total_gib"], out["util_pct"], out["gpu"]), (42.5, 44.99, 3.0, "NVIDIA L40"))

    def test_not_available_values_become_none(self):
        out = gr.parse_smi("1024, 2048, [N/A], [N/A], [N/A], X\n")
        self.assertIsNone(out["power_w"])
        with self.assertRaises(ValueError):
            gr.parse_smi("[N/A], 2048, 1, 1, 1, X")


if __name__ == "__main__":
    unittest.main()
