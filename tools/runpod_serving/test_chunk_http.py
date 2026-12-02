"""Loopback-only HTTP test of the actual serving endpoint with a synthetic MP4."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg and ffprobe required")
class ChunkHttpTest(unittest.TestCase):
    def test_restart_resume_finalize_and_purge(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            video = tmp / "nonfaststart.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=5:duration=2",
                            "-c:v", "mpeg4", str(video)], check=True)
            data = video.read_bytes()
            chunk = max(512, len(data) // 3)
            parts = [data[i:i + chunk] for i in range(0, len(data), chunk)]
            uid = str(uuid.uuid4())
            key_file = tmp / "key"
            key_file.write_text("synthetic-test-key-1234567890")
            uploads = tmp / "uploads"
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            base = f"http://127.0.0.1:{port}"
            env = {**os.environ, "SERVING_KEY_FILE": str(key_file), "SERVING_UPLOAD_ROOT": str(uploads)}

            def start():
                proc = subprocess.Popen([sys.executable, str(HERE / "server.py"), "--latest", str(HERE / "latest.json"),
                                         "--host", "127.0.0.1", "--port", str(port)], env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                for _ in range(40):
                    if proc.poll() is not None:
                        raise AssertionError(proc.stderr.read().decode(errors="replace"))
                    try:
                        urllib.request.urlopen(base + "/health", timeout=0.2).close()
                        return proc
                    except (OSError, urllib.error.URLError):
                        time.sleep(0.05)
                raise AssertionError("loopback server did not start")

            def stop(proc):
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=5)
                proc.stderr.close()

            def call(method, path, body=None, sha=None, authorized=True):
                headers = {"Authorization": "Bearer synthetic-test-key-1234567890" if authorized else "Bearer wrong"}
                if body is not None:
                    headers["Content-Type"] = "application/octet-stream" if sha else "application/json"
                if sha:
                    headers["X-Part-Sha256"] = sha
                req = urllib.request.Request(base + path, data=body, method=method, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=15) as response:
                        return response.status, json.load(response)
                except urllib.error.HTTPError as e:
                    return e.code, json.load(e)

            proc = start()
            try:
                metadata = json.dumps({"upload_id": uid, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                                       "chunk_bytes": chunk}).encode()
                self.assertEqual(401, call("POST", "/v1/uploads", metadata, authorized=False)[0])
                self.assertEqual(201, call("POST", "/v1/uploads", metadata)[0])
                self.assertEqual(409, call("POST", f"/v1/uploads/{uid}/finalize")[0])
                one = hashlib.sha256(parts[1]).hexdigest()
                self.assertEqual(201, call("PUT", f"/v1/uploads/{uid}/parts/1", parts[1], one)[0])
                self.assertEqual(200, call("PUT", f"/v1/uploads/{uid}/parts/1", parts[1], one)[0])
                self.assertEqual(409, call("PUT", f"/v1/uploads/{uid}/parts/1", parts[1], "0" * 64)[0])
                stop(proc)
                proc = start()
                self.assertEqual([1], [p["index"] for p in call("GET", f"/v1/uploads/{uid}")[1]["parts"]])
                for i in [len(parts) - 1, 0, *range(2, len(parts) - 1)]:
                    self.assertEqual(201, call("PUT", f"/v1/uploads/{uid}/parts/{i}", parts[i], hashlib.sha256(parts[i]).hexdigest())[0])
                status, result = call("POST", f"/v1/uploads/{uid}/finalize")
                self.assertEqual((200, "finalized"), (status, result["state"]))
                self.assertEqual(200, call("POST", f"/v1/uploads/{uid}/finalize")[0])
                self.assertEqual(200, call("DELETE", f"/v1/uploads/{uid}")[0])
                self.assertEqual(409, call("POST", "/v1/uploads", metadata)[0])
                self.assertFalse(list((uploads / uid).glob("*.part")))
            finally:
                stop(proc)


if __name__ == "__main__":
    unittest.main()
