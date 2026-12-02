import unittest
import numpy as np
from search import select_peaks
from context_selection import select_context_peaks


class ContextSelectionTests(unittest.TestCase):
    def test_absolute_height_and_no_duration_fill(self):
        x=np.array([0,.49,0,.55,0,.7,0])
        np.testing.assert_array_equal(select_context_peaks(x,60,.5,'absolute_0.5'),[1.5,2.5])
        np.testing.assert_array_equal(select_context_peaks(x,6000,.5,'absolute_0.5'),[1.5,2.5])
        np.testing.assert_array_equal(select_context_peaks(x,60,.5,'absolute_0.6'),[2.5])

    def test_relative_controls_remain_identical(self):
        x=np.random.default_rng(90).uniform(size=400)
        for threshold in ['prom_q75','height_q85','budget_3','budget_6','robust_z2']:
            for distance in [1,3]:np.testing.assert_array_equal(select_context_peaks(x,200,distance,threshold),select_peaks(x,200,distance,threshold))

    def test_flat_and_invalid_scores(self):
        self.assertEqual(len(select_context_peaks(np.ones(20),10,1,'absolute_0.5')),0)
        with self.assertRaises(ValueError):select_context_peaks([0,1,0],2,1,'absolute_1.1')


if __name__=='__main__':unittest.main()
