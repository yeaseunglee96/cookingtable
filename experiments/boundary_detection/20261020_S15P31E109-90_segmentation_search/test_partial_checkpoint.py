import json
import unittest
import zlib
from checkpoint_partial_search import complete_json_records


class PartialCheckpointTest(unittest.TestCase):
    def test_flushed_incomplete_stream_and_unfinished_last_record(self):
        rows=[{'video_id':'a','times_s':[1,2]},{'video_id':'b','times_s':[3]}]
        content=''.join(json.dumps(r)+'\n' for r in rows).encode()+b'{"video_id":"unfinished'
        compressor=zlib.compressobj(wbits=16+zlib.MAX_WBITS)
        partial=compressor.compress(content)+compressor.flush(zlib.Z_SYNC_FLUSH)
        got,eof=complete_json_records(partial)
        self.assertEqual(got,rows);self.assertFalse(eof)
        complete=partial+compressor.flush(zlib.Z_FINISH)
        got,eof=complete_json_records(complete)
        self.assertEqual(got,rows);self.assertTrue(eof)


if __name__=='__main__':unittest.main()
