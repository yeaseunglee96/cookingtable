import importlib.util
import tempfile
import unittest
from pathlib import Path
ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
spec = importlib.util.spec_from_file_location('dataset_validate', ROOT / 'tools/dataset/validate.py')
validation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)
class LabelsTest(unittest.TestCase):
    def check_csv(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'labels.csv'
            path.write_text(text, encoding='utf8')
            return validation.validate_labels(path, 196)
    def test_adjacent_intervals_allowed(self):
        self.assertEqual(self.check_csv('start_s,end_s,label\n5,21.21,기름 두르기\n21.21,25.53,마늘 넣기\n'), 2)
    def test_two_millisecond_overlap_rejected(self):
        with self.assertRaises(ValueError):
            self.check_csv('start_s,end_s,label\n21.27,25.53,마늘 넣기\n25.528,72.151,마늘 볶기\n')
    def test_nonfinite_and_out_of_range_rejected(self):
        for a, b in [('nan', '1'), ('0', 'inf'), ('0', '197'), ('2', '1')]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                self.check_csv(f'start_s,end_s,label\n{a},{b},동작\n')
    def test_catalog_paths_and_existing_labels(self):
        self.assertEqual(validation.verify()['videos'], 181)
if __name__ == '__main__': unittest.main()
