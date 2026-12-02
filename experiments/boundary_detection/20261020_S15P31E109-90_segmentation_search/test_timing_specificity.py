import unittest
import numpy as np
from audit_timing_specificity import evenly_spaced,circular_shift,counts,spacing_cv


class TimingSpecificityTests(unittest.TestCase):
    def test_uniform_spacing_and_one_to_one_collision(self):
        times=evenly_spaced(3,8)
        np.testing.assert_array_equal(times,[2,4,6])
        self.assertEqual(spacing_cv(times,8),0)
        self.assertEqual(counts([71],[70,71]),(1,1,2))

    def test_circular_shift_preserves_count_and_circular_gaps(self):
        original=np.array([1.,2.,7.])
        moved=circular_shift(original,10,4)
        self.assertEqual(len(moved),3)
        self.assertTrue(np.all((moved>=0)&(moved<10)))
        def gaps(x):return np.sort(np.diff(np.r_[x,x[0]+10]))
        np.testing.assert_array_equal(gaps(original),gaps(moved))


if __name__=='__main__':unittest.main()
