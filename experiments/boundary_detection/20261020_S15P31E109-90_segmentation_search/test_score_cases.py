import math
import unittest
import numpy as np
from score_case_features import descriptors,reference_cases
from score_case_neighbors import case_scores


class ScoreCaseTests(unittest.TestCase):
    def test_templates_access_only_allowed_references(self):
        from score_case_inputs import ScoreCaseInputs
        model=ScoreCaseInputs.__new__(ScoreCaseInputs)
        model.references={(0,'query'):['p_only','n_only']}
        model.folds={'query':0,'p_only':1,'n_only':2}
        model.groups={'query':'q','p_only':'a','n_only':'b'}
        model.banks={(0,'p_only'):dict(positive=[0],negative=[]),(0,'n_only'):dict(positive=[],negative=[1])}
        model.features={(0,'p_only','point_raw'):np.array([[1.],[2.]]),(0,'n_only','point_raw'):np.array([[3.],[4.]])}
        p,n,pg,ng=model.templates(0,'query','point_raw')
        np.testing.assert_array_equal(p,[[1.]]);np.testing.assert_array_equal(n,[[4.]])
        self.assertEqual(pg.tolist(),['a']);self.assertEqual(ng.tolist(),['b'])
        # Query/excluded reference banks and features do not exist in this fixture.
        model.folds['p_only']=0
        with self.assertRaises(AssertionError):model.templates(0,'query','point_raw')

    def test_scalar_interpolation_and_centering(self):
        rng=np.random.default_rng(54);times=np.arange(20)/4;anchors=np.array([.125,1.,2.125,4.5]);base=rng.random((4,2));native=rng.random((20,16))
        for context in [False,True]:
            for centered in [False,True]:
                result=descriptors(anchors,base,times,native,context,centered);offsets=[-1,0,1] if context else [0];rows=[]
                for i,t in enumerate(anchors):
                    row=[]
                    for offset in offsets:
                        row.extend(base[i]);target=min(max(t+offset,times[0]),times[-1]);j=min(max(int(np.searchsorted(times,target,side='right'))-1,0),len(times)-2);w=(target-times[j])/(times[j+1]-times[j])
                        row.extend(float(native[j,c])*(1-w)+float(native[j+1,c])*w for c in range(16))
                    rows.append(row)
                expected=np.array(rows);center=np.median(expected,axis=0) if centered else 0
                np.testing.assert_allclose(result['values'],(expected-center)/math.sqrt(expected.shape[1]),atol=1e-14,rtol=0)

    def test_context_keeps_channel_weight_for_constant_native(self):
        rng=np.random.default_rng(3);times=np.arange(40)/4;anchors=np.arange(1,8)/2;base=rng.random((len(anchors),2));native=np.tile(rng.random(16),(40,1))
        for centered in [False,True]:
            a=descriptors(anchors,base,times,native,False,centered)['values'];b=descriptors(anchors,base,times,native,True,centered)['values']
            np.testing.assert_allclose(np.sum((a-a[0])**2,axis=1),np.sum((b-b[0])**2,axis=1),atol=1e-14,rtol=0)

    def test_reference_cases_have_no_oracle_relocation(self):
        times=np.array([.5,1.5,2.,8.,10.,12.,14.]);r=reference_cases(times,[1.,5.])
        np.testing.assert_array_equal(r['positive'],[0]);np.testing.assert_array_equal(r['unrepresented_reference_indices'],[1])
        self.assertTrue((abs(times[r['negative'],None]-np.array([1.,5.])).min(axis=1)>2).all())
        self.assertFalse(set(r['positive'])&set(r['negative']))
        # Dense references can leave no negatives:report,do not invent labels.
        self.assertEqual(len(reference_cases(np.arange(1,8),np.arange(1,8))['negative']),0)

    def test_scalar_case_distances_and_group_minima(self):
        rng=np.random.default_rng(5);q=rng.random((8,6));p=rng.random((9,6));n=rng.random((11,6));pg=np.array(['a','b','c']*3);ng=np.array(['a','b','c','d','e','a','b','c','d','e','f'])
        for balanced in [False,True]:
            r=case_scores(q,p,n,pg,ng,3,balanced);expected=[]
            for row in q:
                means=[]
                for examples,groups in [(p,pg),(n,ng)]:
                    d=[math.fsum(float(x-y)**2 for x,y in zip(row,other)) for other in examples]
                    if balanced:d=[min(x for x,g in zip(d,groups) if g==group) for group in sorted(set(groups))]
                    means.append(math.fsum(sorted(d)[:3])/min(3,len(d)))
                expected.append(means[1]/sum(means))
            np.testing.assert_allclose(r['scores'],expected,atol=1e-14,rtol=0)

    def test_duplicate_group_not_extra_votes_and_zero_neutral(self):
        q=np.array([[0.]]);p=np.array([[0.],[10.],[10.]]);n=np.array([[2.],[2.],[2.]]);groups=['a','b','c']
        original=case_scores(q,p,n,groups,groups,3,True)['scores']
        duplicated=case_scores(q,np.r_[p,np.zeros((30,1))],n,groups+['a']*30,groups,3,True)['scores']
        np.testing.assert_array_equal(original,duplicated)
        self.assertGreater(case_scores(q,np.r_[p,np.zeros((30,1))],n,groups+['a']*30,groups,3,False)['scores'][0],original[0])
        result=case_scores(np.zeros((3,4)),np.zeros((1,4)),np.zeros((1,4)),['a'],['b'],3,True)
        np.testing.assert_array_equal(result['scores'],.5);self.assertTrue(result['neutral'].all())


if __name__=='__main__':unittest.main()
