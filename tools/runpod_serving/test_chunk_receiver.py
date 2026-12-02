import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import uuid
from unittest.mock import patch

from chunk_receiver import ChunkReceiver, UploadError


class ChunkReceiverTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg and ffprobe required")
    def test_resume_order_replay_conflict_and_full_media_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "nonfaststart.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=5:duration=2",
                            "-c:v", "mpeg4", str(clip)], check=True)
            data = clip.read_bytes()
            chunk = max(512, len(data) // 3)
            parts = [data[i:i + chunk] for i in range(0, len(data), chunk)]
            uid = str(uuid.uuid4())
            r = ChunkReceiver(Path(tmp) / "uploads")
            r.create(uid, len(data), hashlib.sha256(data).hexdigest(), chunk)
            with self.assertRaisesRegex(UploadError, "upload_incomplete"):
                r.finalize(uid)
            r.put(uid, 1, parts[1], hashlib.sha256(parts[1]).hexdigest())
            # A new process sees the durable acknowledgement and skips the accepted part.
            r = ChunkReceiver(Path(tmp) / "uploads")
            self.assertEqual([1], [p["index"] for p in r.status(uid)["parts"]])
            self.assertFalse(r.put(uid, 1, parts[1], hashlib.sha256(parts[1]).hexdigest()))
            with self.assertRaisesRegex(UploadError, "part_sha256_mismatch"):
                r.put(uid, 1, bytes(len(parts[1])), hashlib.sha256(parts[1]).hexdigest())
            for i in [len(parts) - 1, 0, *range(2, len(parts) - 1)]:
                r.put(uid, i, parts[i], hashlib.sha256(parts[i]).hexdigest())
            self.assertEqual("finalized", r.finalize(uid)["state"])
            self.assertEqual("finalized", r.finalize(uid)["state"])

    def test_wrong_whole_hash_never_finalizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = ChunkReceiver(tmp)
            uid = str(uuid.uuid4())
            data = b"not an MP4"
            r.create(uid, len(data), "0" * 64, len(data))
            r.put(uid, 0, data, hashlib.sha256(data).hexdigest())
            with self.assertRaisesRegex(UploadError, "upload_sha256_mismatch"):
                r.finalize(uid)
            self.assertEqual("receiving", r.status(uid)["state"])

    def test_incomplete_bytes_are_never_probed(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = ChunkReceiver(tmp)
            uid = str(uuid.uuid4())
            data = b"ftyp" + b"data" + b"moov"
            r.create(uid, len(data), hashlib.sha256(data).hexdigest(), 4)
            r.put(uid, 0, data[:4], hashlib.sha256(data[:4]).hexdigest())
            with patch("chunk_receiver.subprocess.run") as probe:
                with self.assertRaisesRegex(UploadError, "upload_incomplete"):
                    r.finalize(uid)
                probe.assert_not_called()
            for i in (2, 1):
                part = data[i * 4:(i + 1) * 4]
                r.put(uid, i, part, hashlib.sha256(part).hexdigest())
            with patch("chunk_receiver.subprocess.run") as probe:
                probe.return_value.stdout = b'{"format":{"duration":"2.0"},"streams":[{"codec_type":"video"}]}'
                self.assertEqual("finalized", r.finalize(uid)["state"])
                probe.assert_called_once()

    def test_purge_tombstone_blocks_delayed_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            uid = str(uuid.uuid4())
            data = b"data"
            digest = hashlib.sha256(data).hexdigest()
            r = ChunkReceiver(tmp)
            r.create(uid, 4, digest, 4)
            r.put(uid, 0, data, digest)
            self.assertEqual("purged", r.purge(uid)["state"])
            self.assertFalse((Path(tmp) / uid / "0.part").exists())
            r = ChunkReceiver(tmp)
            with self.assertRaisesRegex(UploadError, "upload_purged"):
                r.create(uid, 4, digest, 4)
            with self.assertRaisesRegex(UploadError, "upload_purged"):
                r.put(uid, 0, data, digest)


if __name__ == "__main__":
    unittest.main()
