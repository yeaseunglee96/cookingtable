"""포팅 회귀 검사: 실제 범위 HTTP와 합성 영상만 사용하며 EK100은 받지 않는다."""
import contextlib
import http.server
import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("fetch_windows", pathlib.Path(__file__).with_name("fetch_windows.py"))
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


@contextlib.contextmanager
def serve(data, ranges=True):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if ranges:
                a, b = map(int, self.headers["Range"].removeprefix("bytes=").split("-"))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
                body = data[a:b + 1]
            else:
                self.send_response(200)
                body = data
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/video.mp4"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


class FetchTests(unittest.TestCase):
    def test_linux_sparse_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "sparse.mp4"
            m.create_sparse(p, 1 << 30)
            self.assertEqual(p.stat().st_size, 1 << 30)
            self.assertLess(p.stat().st_blocks * 512, 1 << 20)

    def test_windows_uses_fsutil_without_expanding_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "sparse.mp4"
            with patch.object(m.os, "name", "nt"), patch.object(m.subprocess, "run") as run:
                m.create_sparse(p, 1 << 30)
            self.assertEqual(run.call_args.args[0][:3], ["fsutil", "sparse", "setflag"])
            self.assertEqual(p.stat().st_size, 0)

    def test_range_response_and_rejection_of_full_download(self):
        with serve(b"0123456789") as url:
            self.assertEqual(m.get(url, 2, 5), b"2345")
        with serve(b"0123456789", ranges=False) as url, patch.object(m.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "did not honor byte range"):
                m.get(url, 2, 5)

    def test_synthetic_video_download_decode_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            source = root / "source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30",
                            "-t", "8", "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast", str(source)], check=True)
            data = source.read_bytes()
            manifest = root / "manifest.jsonl"
            with serve(data) as url, patch.object(m, "OUT", root / "output"), patch.object(m, "MANIFEST", manifest), \
                    patch.object(m, "remote", return_value=(url, len(data))):
                window = dict(video_id="P01_01", start_s=2, dur_s=3)
                row = m.fetch(window)
                self.assertTrue(row["ok"], row)
                self.assertAlmostEqual(row["clip_duration_s"], 3, delta=.1)
                self.assertIsNone(m.fetch(window))
                self.assertEqual(len(manifest.read_text().splitlines()), 1)
                dest = root / "output/clips/P01_01_s2.mp4"
                dest.write_bytes(b"corrupted")
                with self.assertRaisesRegex(ValueError, "덮어쓰지"):
                    m.fetch(window)
                self.assertEqual(dest.read_bytes(), b"corrupted")

    def test_cli_custom_paths_check_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "epic_55_splits.csv").write_text("video_id,split\nP01_01,train\n")
            (root / "video_sizes.csv").write_text("video_id,bytes\nP01_01,100\n")
            candidates = root / "candidates.json"
            candidates.write_text(json.dumps(dict(windows=[dict(video_id="P01_01", start_s=0, dur_s=3)])))
            result = subprocess.run([sys.executable, str(pathlib.Path(m.__file__)), str(candidates),
                                     "--data-dir", str(root), "--out-dir", str(root / "out"),
                                     "--manifest", str(root / "records.jsonl"), "--check-only"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["clips"], 1)
            self.assertFalse((root / "out").exists())
            self.assertFalse((root / "records.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
