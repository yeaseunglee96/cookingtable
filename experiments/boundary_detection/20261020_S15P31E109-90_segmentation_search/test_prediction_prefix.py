import gzip
import json
import unittest
import zlib
from verify_prediction_prefix import decode_prefix


class PredictionPrefixTests(unittest.TestCase):
    def test_missing_footer_can_still_verify_complete_lines(self):
        rows=[dict(config_id='a',video_id='b',times_s=[1,2]),dict(config_id='c',video_id='b',times_s=[3])]
        raw=gzip.compress(('\n'.join(json.dumps(r) for r in rows)+'\n').encode())
        actual,metadata=decode_prefix(raw)
        self.assertEqual(actual,rows);self.assertTrue(metadata['gzip_member_complete'])
        actual,metadata=decode_prefix(raw[:-5])
        self.assertEqual(actual,rows);self.assertFalse(metadata['gzip_member_complete'])

    def test_incomplete_json_tail_is_not_a_record(self):
        raw=gzip.compress(b'{"times_s":[1]}\n{"times_s":[')
        rows,metadata=decode_prefix(raw)
        self.assertEqual(rows,[dict(times_s=[1])])
        self.assertGreater(metadata['discarded_incomplete_line_bytes'],0)

    def test_corrupt_header_is_an_error(self):
        with self.assertRaises(zlib.error):decode_prefix(b'not a gzip stream')


if __name__=='__main__':
    unittest.main()
