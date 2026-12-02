import unittest
import numpy as np
from flow_features import describe


class FlowTests(unittest.TestCase):
    def test_camera_translation_removed(self):
        flow=np.zeros((32,32,2),np.float32);flow[:]=[3,-2]
        np.testing.assert_allclose(describe(flow),0)

    def test_local_motion_not_erased(self):
        flow=np.zeros((32,32,2),np.float32);flow[:8,:8,0]=2
        result=describe(flow);self.assertEqual(result.shape,(16,7));self.assertGreater(result[0,0],0);self.assertEqual(result[-1,0],0)


if __name__=='__main__':unittest.main()
