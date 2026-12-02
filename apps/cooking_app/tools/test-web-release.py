import importlib.util
from pathlib import Path
import tarfile
import tempfile
import unittest
import shutil

spec = importlib.util.spec_from_file_location("web_pack", Path(__file__).with_name("pack-web-release.py"))
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)


class WebReleaseTests(unittest.TestCase):
    def test_font_beyond_260_characters_survives_the_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "web"
            web.long_path(root).mkdir()
            (web.long_path(root) / "index.html").write_text("<html></html>", encoding="utf8")
            relative = "/".join(["assets"] + ["nested-export-" + str(i) + "-" + "x" * 28 for i in range(7)] + ["Ionicons.hash.ttf"])
            font = web.long_path(root / relative)
            self.assertGreater(len(str(font)), 260)
            font.parent.mkdir(parents=True)
            font.write_bytes(b"long-path-font-proof")
            target = Path(directory) / "web.tar"
            self.assertEqual(web.pack(root, target)["files"], 2)
            with tarfile.open(target) as archive:
                self.assertEqual(archive.extractfile(relative).read(), b"long-path-font-proof")
            # TemporaryDirectory's own Windows cleanup does not use extended paths.
            self.assertTrue(root.resolve().is_relative_to(Path(directory).resolve()))
            shutil.rmtree(web.long_path(root))

    def test_missing_export_and_existing_or_nested_archive_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "web"
            root.mkdir()
            target = Path(directory) / "web.tar"
            with self.assertRaises(ValueError):
                web.pack(root, target)
            (root / "index.html").write_text("<html></html>", encoding="utf8")
            with self.assertRaises(ValueError):
                web.pack(root, root / "web.tar")
            target.write_bytes(b"preserve existing release")
            with self.assertRaises(ValueError):
                web.pack(root, target)
            self.assertEqual(target.read_bytes(), b"preserve existing release")


if __name__ == "__main__":
    unittest.main()
