import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("prepare", Path(__file__).with_name("prepare-native-source.py"))
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)

class NativeSourceTests(unittest.TestCase):
    def source(self, root):
        source = root / "source"
        native = source / "modules/split-keepalive"
        native.mkdir(parents=True)
        (native / "expo-module.config.json").write_text('{"android":{"modules":["expo.modules.splitkeepalive.SplitKeepAliveModule"]}}')
        files = ["build.gradle", "src/main/AndroidManifest.xml", "src/main/java/expo/modules/splitkeepalive/SplitKeepAliveModule.kt", "src/main/java/expo/modules/splitkeepalive/SplitKeepAliveService.kt", "src/main/res/layout/split_notice_small.xml", "src/main/res/layout/split_notice_big.xml"]
        for name in files:
            path = native / "android" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        for name in ["android/stale-generated", "node_modules/stale-dependency", "assets/keep.bin"]:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"retained source bytes")
        return source

    def test_generated_root_is_excluded_but_nested_native_sources_survive(self):
        with tempfile.TemporaryDirectory(prefix="native-source-821-") as tmp:
            root = Path(tmp)
            source = self.source(root)
            target = prepare.prepare(source, root / "target")
            self.assertFalse((target / "android").exists())
            self.assertFalse((target / "node_modules").exists())
            native = "modules/split-keepalive/android/src/main/java/expo/modules/splitkeepalive/SplitKeepAliveService.kt"
            self.assertEqual((target / native).read_bytes(), (source / native).read_bytes())
            self.assertEqual((target / "assets/keep.bin").read_bytes(), b"retained source bytes")

    def test_incomplete_source_and_existing_destination_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="native-source-821-") as tmp:
            root = Path(tmp)
            source = self.source(root)
            with self.assertRaises(ValueError):
                prepare.prepare(source, source / "nested")
            existing = root / "existing"
            existing.mkdir()
            (existing / "keep.txt").write_text("preserve")
            with self.assertRaises(ValueError):
                prepare.prepare(source, existing)
            self.assertEqual((existing / "keep.txt").read_text(), "preserve")
            missing = source / "modules/split-keepalive/android/build.gradle"
            missing.unlink()
            with self.assertRaisesRegex(ValueError, "Local Android module was omitted"):
                prepare.prepare(source, root / "target")
            self.assertFalse((root / "target").exists())

if __name__ == "__main__":
    unittest.main()
