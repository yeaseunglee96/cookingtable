"""GPU 없이 완성 체크포인트만 노출되는지 검증한다."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import checkpoint_store
from checkpoint_store import digest_inputs, latest, publish


class CheckpointStoreTest(unittest.TestCase):
    def test_completed_generation_and_mismatched_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            (data / "one.jpg").write_bytes(b"frame")
            examples = [{"sheets": ["one.jpg"], "prompt": "p", "target": "t"}]
            fingerprint = digest_inputs(data, examples, {"lr": 1e-4})

            def adapter(folder):
                folder.mkdir()
                (folder / "adapter_config.json").write_text("{}", encoding="utf-8")

            def state(path):
                path.write_bytes(b"state")

            ack = root / "ack.json"
            folder = publish(root / "checkpoints", ack, fingerprint, 1,
                             {"epoch": 0, "index": 1}, adapter, state)
            self.assertEqual(latest(root / "checkpoints", fingerprint)[0], folder)
            self.assertEqual(json.loads(ack.read_text(encoding="utf-8"))["step"], 1)
            (data / "one.jpg").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "해시"):
                latest(root / "checkpoints", digest_inputs(data, examples, {"lr": 1e-4}))

    def test_failed_save_does_not_publish_or_acknowledge(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ack = root / "ack.json"

            def failed_state(path):
                raise OSError("write failed")

            with self.assertRaises(OSError):
                publish(root / "checkpoints", ack, "digest", 0,
                        {"epoch": 0, "index": 0}, lambda folder: folder.mkdir(), failed_state)
            self.assertFalse(ack.exists())
            self.assertFalse((root / "checkpoints" / "latest.json").exists())

    def test_retains_two_generations_only_after_acknowledgment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            out, ack = root / "checkpoints", root / "ack.json"

            def adapter(folder):
                folder.mkdir()
                (folder / "adapter_config.json").write_text("{}", encoding="utf-8")

            def state(path):
                path.write_bytes(b"state")

            for step in range(4):
                publish(out, ack, "digest", step, {"epoch": step, "index": 0}, adapter, state)
            saved = sorted(folder.name for folder in out.glob("step-*") if folder.is_dir())
            self.assertEqual([int(name.split("-")[1]) for name in saved], [2, 3])
            self.assertEqual(latest(out, "digest")[1]["step"], 3)
            self.assertEqual(json.loads(ack.read_text(encoding="utf-8"))["step"], 3)

            original = checkpoint_store._atomic_json

            def fail_ack(path, value):
                if Path(path) == ack:
                    raise OSError("ack failed")
                return original(path, value)

            with patch.object(checkpoint_store, "_atomic_json", side_effect=fail_ack):
                with self.assertRaisesRegex(OSError, "ack failed"):
                    publish(out, ack, "digest", 4, {"epoch": 4, "index": 0}, adapter, state)
            self.assertEqual(json.loads(ack.read_text(encoding="utf-8"))["step"], 3)
            self.assertTrue(all((out / name).is_dir() for name in saved))


if __name__ == "__main__":
    unittest.main()
