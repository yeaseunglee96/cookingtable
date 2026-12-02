import math
import unittest
import numpy as np
from segment_template_energy import FeatureMoments
from motion_temporal_features import descriptor,view_spec,VIEWS,WINDOWS


class MotionTemporalTests(unittest.TestCase):
    def test_local_motion_level_is_retained_only_by_profile(self):
        m=FeatureMoments([0,1,2,3],np.array([[0.],[0.],[4.],[4.]]),4)
        np.testing.assert_allclose(descriptor(m,[.5],.25,'contrast'),0,atol=1e-14,rtol=0)
        np.testing.assert_allclose(descriptor(m,[.5],.25,'profile'),np.full((1,3),-1/math.sqrt(3)),atol=1e-14,rtol=0)

    def test_both_forms_match_scalar_overlap_with_edge_extension(self):
        m=FeatureMoments([0,.25,.5,.75,1],np.array([[0.,2.],[4.,0.],[1.,3.],[2.,0.],[0.,1.]]),1.19)
        centers=[0,.13,.505,1.19]
        for width in WINDOWS:
            for mode in ['profile','contrast']:
                expected=[]
                for t in centers:
                    bins=[]
                    for k in range(3):
                        a=t-width+2*width*k/3;b=t-width+2*width*(k+1)/3;vector=[]
                        for c in range(2):
                            terms=[max(0,min(b,r)-max(a,l))*x[c] for l,r,x in zip(m.edges[:-1],m.edges[1:],m.values)]
                            terms += [max(0,min(b,0)-a)*m.values[0,c],max(0,b-max(a,m.duration))*m.values[-1,c]]
                            vector.append(math.fsum(terms)/(b-a))
                        bins.append(vector)
                    mu=np.mean(bins,axis=0) if mode=='contrast' else np.zeros(2)
                    expected.append(((np.asarray(bins)-mu)/math.sqrt(3)).reshape(-1))
                np.testing.assert_allclose(descriptor(m,centers,width,mode),expected,atol=1e-12,rtol=0)

    def test_fixed_views_and_unknown_mode_rejection(self):
        self.assertEqual(len(VIEWS),6)
        self.assertEqual({view_spec(v) for v in VIEWS},{(k,m) for k in ['hof','mbh','joint'] for m in ['contrast','profile']})
        with self.assertRaises(AssertionError):view_spec('unknown_profile')
        m=FeatureMoments([0,1],np.array([[0.],[1.]]),2)
        with self.assertRaises(AssertionError):descriptor(m,[1.],.5,'unknown')


if __name__=='__main__':unittest.main()
