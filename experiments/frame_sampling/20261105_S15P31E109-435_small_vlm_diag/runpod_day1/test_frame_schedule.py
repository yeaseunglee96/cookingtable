"""GPU 없이 전체/희소 입력의 판독 범위와 누락 거절을 확인한다."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("vlm_read", HERE / "vlm_read.py")
vlm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vlm)


class FrameScheduleTest(unittest.TestCase):
    def test_sparse_preserves_full_coverage(self):
        manifest = json.loads((HERE / "runpod_day1/frames_manifest.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for clip, data in manifest["clips"].items():
                folder = root / clip
                folder.mkdir()
                for t in range(data["seconds"]):
                    (folder / f"{t:05d}.jpg").touch()
            with patch.object(vlm, "FRAMES", root), patch.dict(os.environ, {}, clear=True):
                full = {v: vlm.frame_schedule(v, 3) for v in manifest["clips"]}
                for frame in root.glob("*/*.jpg"):
                    if int(frame.stem) % 3:
                        frame.unlink()
                with patch.dict(os.environ, {"FRAMES_MANIFEST": str(HERE / "runpod_day1/frames_manifest.json")}):
                    sparse = {v: vlm.frame_schedule(v, 3) for v in manifest["clips"]}
                    self.assertEqual(full, sparse)
                    self.assertEqual(sum(len(ts) for _, ts in sparse.values()), 3026)
                    self.assertEqual(sum((len(ts) + 7) // 8 for _, ts in sparse.values()), 382)
                    clip = next(iter(sparse))
                    (root / clip / "00003.jpg").unlink()
                    with self.assertRaisesRegex(ValueError, "필수 프레임 누락"):
                        vlm.frame_schedule(clip, 3)

    def test_empty_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vlm, "FRAMES", Path(tmp)):
            with self.assertRaisesRegex(ValueError, "입력 프레임이 없습니다"):
                vlm.frame_schedule("없는_클립", 3)


if __name__ == "__main__":
    unittest.main()
