import unittest
import numpy as np
from temporal_boundary_model import ratio


class TemporalBoundaryRatioTests(unittest.TestCase):
    def test_neutrality_and_distance_orientation(self):
        scores,neutral=ratio([0,1,3,1e-14],[0,3,1,2e-14],1e-12)
        np.testing.assert_array_equal(scores,[.5,.75,.25,.5])
        self.assertEqual(neutral,2)


if __name__=='__main__':unittest.main()
