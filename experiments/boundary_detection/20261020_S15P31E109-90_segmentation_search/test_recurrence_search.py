import unittest
import numpy as np
from recurrence_search import subsequence_distances,nearest_nontrivial,corrected_arc,recurrence_scores


class RecurrenceTests(unittest.TestCase):
    def test_distance_and_neighbors_against_brute_force(self):
        x=np.random.default_rng(90).normal(size=(19,4));m=4;n=len(x)-m+1
        dist=subsequence_distances(x,m)
        expected=np.array([[np.sum((x[i:i+m]-x[j:j+m])**2)/m for j in range(n)] for i in range(n)])
        np.testing.assert_allclose(dist,expected,atol=1e-12)
        nearest,values=nearest_nontrivial(dist,m,.5)
        for i in range(n):
            valid=[j for j in range(n) if abs(i-j)>2]
            j=min(valid,key=lambda j:expected[i,j])
            self.assertEqual(nearest[i],j);self.assertAlmostEqual(values[i],expected[i,j])

    def test_directed_arc_counts_against_explicit_crossings(self):
        nearest=np.array([3,4,0,1,2]);arc,cac=corrected_arc(nearest,1)
        explicit=[sum(min(i,j)<=k<max(i,j) for i,j in enumerate(nearest)) for k in range(5)]
        np.testing.assert_array_equal(arc,explicit)
        self.assertTrue(np.all((cac>=0)&(cac<=1)));self.assertEqual(cac[0],1);self.assertEqual(cac[-1],1)

    def test_constant_sequence_produces_no_artificial_novelty(self):
        scores,_=recurrence_scores(np.ones((40,3)),4,.5)
        for score in scores.values():np.testing.assert_array_equal(score,np.zeros(37))


if __name__=='__main__':unittest.main()
