import itertools
import unittest
import numpy as np
from segment_template_energy import FeatureMoments,interval_energies
from segment_path_decoder import decode


def direct_span(moments,start,end):
    w=np.array([max(0.,min(end,b)-max(start,a)) for a,b in zip(moments.edges[:-1],moments.edges[1:])])
    return w,moments.values


class SegmentTests(unittest.TestCase):
    def test_rounding_only_clips_observation_not_original_label_duration(self):
        from segment_template_inputs import segment_cases
        m=FeatureMoments([0,.5,1.],np.array([[1.,0.],[0.,1.],[2.,0.]]),1.2)
        b=segment_cases(m,[dict(start_s=.7,end_s=1.2003)],.001)
        self.assertEqual(b['original_ends'],[1.2003]);self.assertEqual(b['ends'],[1.2]);self.assertAlmostEqual(b['durations'][0],.5003)
        w,x=direct_span(m,.7,1.2);np.testing.assert_allclose(b['centroids'][0],np.sum(w[:,None]*x,axis=0)/.5,atol=1e-14,rtol=0)
        self.assertEqual(b['clipped_instances'],1)
        with self.assertRaises(AssertionError):segment_cases(m,[dict(start_s=.7,end_s=1.21)],.001)

    def test_prototypes_never_access_query_or_excluded_banks(self):
        from segment_template_inputs import SegmentTemplateInputs
        model=SegmentTemplateInputs.__new__(SegmentTemplateInputs)
        model.references={(0,'q'):['a','b']};model.folds={'q':0,'a':1,'b':2};model.groups={'q':'gq','a':'ga','b':'gb'}
        model.banks={(0,'a'):dict(centroids=np.array([[1.,2.]]),durations=np.array([3.])),(0,'b'):dict(centroids=np.array([[4.,5.],[6.,7.]]),durations=np.array([8.,9.]))}
        c,d,s=model.prototypes(0,'q');np.testing.assert_array_equal(c,[[1,2],[4,5],[6,7]]);np.testing.assert_array_equal(d,[3,8,9]);self.assertEqual(s,[('a',0),('b',0),('b',1)])
        model.groups['a']='gq'
        with self.assertRaises(AssertionError):model.prototypes(0,'q')

    def test_fractional_moments_and_unlabeled_normalization(self):
        rng=np.random.default_rng(55);m=FeatureMoments(np.arange(8)/2,rng.random((8,9)),3.72)
        np.testing.assert_allclose(m.first[-1],0,atol=1e-14,rtol=0);self.assertAlmostEqual(m.second[-1],3.72)
        for start,end in [(0,.13),(.37,1.28),(2.99,3.72),(0,3.72)]:
            s,q,d=m.spans([start],[end]);w,x=direct_span(m,start,end)
            np.testing.assert_allclose(s[0],sum((wi*xi for wi,xi in zip(w,x))),atol=1e-14,rtol=0)
            self.assertAlmostEqual(q[0],sum(wi*sum(xi*xi) for wi,xi in zip(w,x)));self.assertAlmostEqual(d[0],end-start)
        z=FeatureMoments([0,.5],np.ones((2,3)),1.1);np.testing.assert_array_equal(z.values,0);self.assertEqual(z.scale,1)

    def test_all_interval_costs_against_direct_frame_subtraction(self):
        rng=np.random.default_rng(7);m=FeatureMoments(np.arange(12)/2,rng.random((12,5)),5.91);edges=np.array([0,.13,.72,1.28,3.41,5.91]);c=rng.random((7,5));lengths=np.array([.1,.5,1,2,3,5,10])
        own=interval_energies(m,edges)
        for weight in [0,.25,1.]:
            actual=interval_energies(m,edges,c,lengths,weight,block=3)
            for i,j in itertools.combinations(range(len(edges)),2):
                w,x=direct_span(m,edges[i],edges[j]);d=edges[j]-edges[i]
                expected=min(sum(wi*sum((xi-center)**2) for wi,xi in zip(w,x))+weight*d*np.log(d/length)**2 for center,length in zip(c,lengths))/60
                self.assertAlmostEqual(actual[i,j],expected,places=12);self.assertLessEqual(own[i,j],actual[i,j]+1e-12)

    def test_decoder_all_paths_random_capped_and_uncapped(self):
        rng=np.random.default_rng(21)
        for n in range(2,10):
            edges=np.r_[0,np.cumsum(rng.random(n-1)+.1)];u=rng.normal(0,.4,n-2);cost=np.full((n,n),np.inf);cost[np.triu_indices(n,1)]=rng.random(n*(n-1)//2)
            for weight,spacing,cap in itertools.product([0.,.3,1.],[0.,.8],[None,0,1,3]):
                actual=decode(edges,u,cost,weight,spacing,cap);paths=[]
                for bits in itertools.product([False,True],repeat=n-2):
                    ids=[i+1 for i,b in enumerate(bits) if b]
                    if cap is not None and len(ids)>cap:continue
                    if any(edges[b]-edges[a]<spacing-1e-9 for a,b in zip(ids,ids[1:])):continue
                    full=[0]+ids+[n-1];value=sum(u[i-1] for i in ids)-weight*sum(cost[a,b] for a,b in zip(full,full[1:]));paths.append((value,ids))
                best=max(v for v,_ in paths);self.assertAlmostEqual(actual['objective'],best,places=12)
                self.assertTrue(any(ids==actual['edge_indices'] and abs(v-best)<1e-12 for v,ids in paths))

    def test_negative_boundary_utility_can_be_needed_by_whole_path(self):
        edges=[0,1,2,3];cost=np.full((4,4),np.inf);cost[np.triu_indices(4,1)]=10;cost[0,1]=cost[1,3]=0
        actual=decode(edges,[-.2,.1],cost,1.,spacing=2.)
        self.assertEqual(actual['times'].tolist(),[1.]);self.assertAlmostEqual(actual['objective'],-.2)
        empty=decode(edges,[0.,0.],np.zeros((4,4)),0.);self.assertEqual(empty['times'].tolist(),[])


if __name__=='__main__':unittest.main()
