import unittest
import numpy as np
from archived_blend import blend


class BlendTests(unittest.TestCase):
    def test_endpoints_and_convex_bounds(self):
        raw=np.array([.2,.6,.5]);rank=np.array([.9,.1,.5])
        np.testing.assert_array_equal(blend(raw,rank,0),raw)
        np.testing.assert_array_equal(blend(raw,rank,1),rank)
        for weight in [.25,.5,.75]:
            result=blend(raw,rank,weight)
            self.assertTrue(np.all(result>=np.minimum(raw,rank)))
            self.assertTrue(np.all(result<=np.maximum(raw,rank)))

    def test_raw_confidence_retained_at_equal_rank(self):
        score=blend([.2,.8],[.9,.9],.5)
        self.assertAlmostEqual(score[1]-score[0],.3)


if __name__=='__main__':unittest.main()
