import math
import unittest
import numpy as np
from segment_template_energy import FeatureMoments
from temporal_bin_features import temporal_bins


class TemporalBinTests(unittest.TestCase):
    def test_constant_signal_and_edge_extension(self):
        m=FeatureMoments([0,.17,.91],np.full((3,4),7.),1.13)
        np.testing.assert_allclose(temporal_bins(m,[0,.001,.5,1.13],4),0,atol=1e-14)

    def test_independent_scalar_overlap_at_irregular_points(self):
        m=FeatureMoments([0,.21,.7,1.6,2.01],np.array([[1,2],[3,1],[0,4],[2,-1],[5,2]]),2.19)
        centers=[0,.33,1.002,2.19]
        for width in [.1,1,4]:
            expected=[]
            for t in centers:
                bins=[]
                for a,b in zip(t+width*np.array([-1.,-1/3,1/3]),t+width*np.array([-1/3,1/3,1.])):
                    vector=[]
                    for col in range(2):
                        terms=[max(0,min(b,r)-max(a,l))*x[col] for l,r,x in zip(m.edges[:-1],m.edges[1:],m.values)]
                        terms += [max(0,min(b,0)-a)*m.values[0,col],max(0,b-max(a,m.duration))*m.values[-1,col]]
                        vector.append(math.fsum(terms)/(b-a))
                    bins.append(vector)
                mean=[math.fsum(v[col] for v in bins)/3 for col in range(2)]
                expected.append([(v[col]-mean[col])/math.sqrt(3) for v in bins for col in range(2)])
            np.testing.assert_allclose(temporal_bins(m,centers,width),expected,atol=1e-12,rtol=0)

    def test_short_transient_not_erased_by_same_whole_mean(self):
        # The normalized full-video means are both zero;local contrasts differ.
        a=FeatureMoments([0,1,2],np.array([[1.],[0.],[1.]]),3)
        b=FeatureMoments([0,1,2],np.array([[0.],[2.],[0.]]),3)
        np.testing.assert_allclose(a.first[-1],b.first[-1],atol=1e-14)
        x=temporal_bins(a,[1.5],1.5);y=temporal_bins(b,[1.5],1.5)
        self.assertGreater(float(np.linalg.norm(x)),.1)
        np.testing.assert_allclose(x,-y,atol=1e-14)
        # Three blocks sum to zero without discarding their signed order.
        np.testing.assert_allclose(x.reshape(1,3,1).sum(axis=1),0,atol=1e-14)


if __name__=='__main__':unittest.main()
