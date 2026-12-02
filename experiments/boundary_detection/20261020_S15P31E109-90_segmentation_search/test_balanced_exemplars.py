import unittest
import numpy as np
from balanced_exemplars import select_exemplars,midpoint_subset


class BalancedExemplarTests(unittest.TestCase):
    def test_all_control_and_inputs_preserved(self):
        p=np.array([2,8,15]);n=np.arange(20)
        a,b=select_exemplars(p,n,'all')
        np.testing.assert_array_equal(a,p);np.testing.assert_array_equal(b,n)
        a[0]=100
        np.testing.assert_array_equal(p,[2,8,15])

    def test_balanced_sizes_and_midpoint_coverage(self):
        p=np.array([2,8,15,21]);n=np.arange(20)
        a,b=select_exemplars(p,n,'balanced')
        np.testing.assert_array_equal(a,p)
        np.testing.assert_array_equal(b,[2,7,12,17])
        np.testing.assert_array_equal(select_exemplars(p,n,'balanced')[1],b)

    def test_background_shorter_and_singleton(self):
        p,n=select_exemplars(np.arange(10),[20,40],'balanced')
        np.testing.assert_array_equal(p,[2,7]);np.testing.assert_array_equal(n,[20,40])
        np.testing.assert_array_equal(midpoint_subset(np.arange(9),1),[4])
        with self.assertRaises(ValueError):select_exemplars([1],[2],'unknown')
