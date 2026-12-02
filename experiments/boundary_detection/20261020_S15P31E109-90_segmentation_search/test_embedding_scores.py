import unittest
import numpy as np
from local_embedding_search import cosine_window


class DescriptorScoreTests(unittest.TestCase):
    def test_constant_appearance_has_no_cosine_change(self):
        x=np.tile(np.array([1.,0.]),(30,1))
        np.testing.assert_allclose(cosine_window(x,1),0,atol=1e-12)

    def test_orthogonal_state_change_is_centered(self):
        x=np.r_[np.tile([1.,0.],(20,1)),np.tile([0.,1.],(20,1))]
        score=cosine_window(x,1)
        self.assertEqual(int(np.argmax(score)),20)
        self.assertAlmostEqual(score[20],1)


if __name__=='__main__':unittest.main()
