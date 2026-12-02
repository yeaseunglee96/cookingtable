import math
import unittest
import numpy as np
from temporal_boundary_banks import boundary_bank,event_squared_distances,nearest_mean


class TemporalBoundaryBankTests(unittest.TestCase):
    def test_edge_augmentation_keeps_every_original_event(self):
        b=boundary_bank([.25,1,5,9.8],[2,3,7.5,9.5],10.)
        self.assertEqual(b['dropped_augmented_centers'],2)
        np.testing.assert_array_equal(np.unique(b['augmented_event_index']),np.arange(4))
        np.testing.assert_array_equal(b['augmented_times'][b['augmented_offsets']==0],b['positive_times'])
        np.testing.assert_array_equal(b['negatives']['proposals'],[7.5])

    def test_background_margin_and_explicit_fallback(self):
        b=boundary_bank([5],[4.5,5.5],12.)
        self.assertTrue(b['proposal_uniform_fallback'])
        np.testing.assert_array_equal(b['negatives']['uniform'],[1,9,11])
        np.testing.assert_array_equal(b['negatives']['proposals'],[1,9,11])

    def test_distinct_events_not_jitter_multiplicity(self):
        q=np.array([[0.,0.],[2.,1.]])
        t=np.array([[.1,0],[.2,0],[.3,0],[1.,0],[3.,1],[3.1,1]])
        ids=np.array([0,0,0,1,2,2]);actual=event_squared_distances(q,t,ids,3,block=1)
        expected=np.array([[min(math.fsum((float(a)-float(b))**2 for a,b in zip(x,y)) for y in t[ids==e]) for e in range(3)] for x in q])
        np.testing.assert_allclose(actual,expected,atol=1e-14,rtol=0)
        np.testing.assert_allclose(nearest_mean(actual,2),np.sort(expected,axis=1)[:,:2].mean(axis=1),atol=1e-14)
        # Replicating samples inside one event does not create more event neighbors.
        doubled=np.repeat(t,2,axis=0);newids=np.repeat(ids,2)
        np.testing.assert_allclose(event_squared_distances(q,doubled,newids,3),actual,atol=1e-14)


if __name__=='__main__':unittest.main()
