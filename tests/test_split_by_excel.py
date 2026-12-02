import datetime as dt
import importlib.util
import math
import unittest
from pathlib import Path

import pandas as pd

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
spec = importlib.util.spec_from_file_location('split_by_excel', ROOT / 'tools/dataset/split_by_excel.py')
split = importlib.util.module_from_spec(spec)
spec.loader.exec_module(split)
class ToSecondsTest(unittest.TestCase):
    def test_cell_formats(self):
        for value, expected in [('0:04:22', 262), ('01:07:44', 4064), ('04:22', 262), ('1:00:00.5', 3600.5),
                                (dt.time(0, 0, 30), 30), (pd.Timedelta(seconds=90), 90), (12, 12)]:
            with self.subTest(value=value):
                self.assertEqual(split.to_seconds(value), expected)
    def test_blank_and_text_ignored(self):
        for value in [None, math.nan, '', 'abc']:
            with self.subTest(value=value):
                self.assertIsNone(split.to_seconds(value))
class ReadRowsTest(unittest.TestCase):
    def test_header_offset_and_food_fill(self):
        raw = pd.DataFrame([[None] * 6,
                            [None, 'Video Name', 'Number', 'Food', 'Start', 'End'],
                            [None, 'abc', 1, '볶음밥', '0:00:00', '0:04:22'],
                            [None, None, 2, None, '0:04:23', '0:10:54'],
                            [None, None, 3, '면', '0:10:55', '0:15:35'],
                            [None, None, None, None, None, None]])
        rows, declared = split.read_rows(raw)
        self.assertEqual(declared, 'abc')
        self.assertEqual(rows, [(0, 262, '볶음밥'), (263, 654, '볶음밥'), (655, 935, '면')])
    def test_missing_header(self):
        self.assertEqual(split.read_rows(pd.DataFrame([['a', 'b']])), ([], None))
if __name__ == '__main__': unittest.main()
