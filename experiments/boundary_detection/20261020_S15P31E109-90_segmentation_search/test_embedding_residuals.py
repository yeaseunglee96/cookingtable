import unittest
import numpy as np
from embedding_residual_search import variants,novelty


class ResidualTests(unittest.TestCase):
    def test_constant_video_has_no_residual_event(self):
        for name,x in variants(np.ones((40,8))).items():
            np.testing.assert_allclose(novelty(x,1),0,atol=1e-7)

    def test_centering_removes_static_context_translation(self):
        rng=np.random.default_rng(1);x=rng.normal(size=(40,8));shift=rng.normal(size=8)
        np.testing.assert_allclose(variants(x)['centered'],variants(x+shift)['centered'],atol=1e-6)


if __name__=='__main__':unittest.main()
