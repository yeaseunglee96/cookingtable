"""Brute-force scalar reverse ranking and meaningful ambiguity/control checks."""
import math
import unittest
import numpy as np
from reciprocal_profile_scores import reverse_supported_scores


def brute(query, positive, negative, reverse_k, neighbors):
    d = lambda a,b:math.fsum((float(x)-float(y))**2 for x,y in zip(a,b))
    scores=[];supports=[];counts=[]
    kp=min(neighbors,len(positive));kn=min(neighbors,len(negative))
    cutoffs=[sorted(d(q,p) for q in query)[min(reverse_k,len(query))-1] for p in positive]
    for q in query:
        candidates=sorted(d(q,p) for p,c in zip(positive,cutoffs) if d(q,p)<=c+1e-12)
        counts.append(len(candidates));supports.append(len(candidates)>=kp)
        if len(candidates)<kp:scores.append(0.);continue
        p=math.fsum(candidates[:kp])/kp;n=math.fsum(sorted(d(q,x) for x in negative)[:kn])/kn
        scores.append(n/(p+n) if p+n>1e-12 else .5)
    return np.array(scores),np.array(supports),np.array(counts)


class ReciprocalTests(unittest.TestCase):
    def test_random_brute_force(self):
        rng=np.random.default_rng(5301)
        for _ in range(40):
            q=rng.normal(size=(int(rng.integers(1,15)),5));p=rng.normal(size=(int(rng.integers(1,10)),5));n=rng.normal(size=(int(rng.integers(1,12)),5))
            actual=reverse_supported_scores(q,p,n,[1,3,7,20])
            for k in [1,3,7,20]:
                score,support,count=brute(q,p,n,k,3);r=actual['reverse'+str(k)]
                np.testing.assert_allclose(r['scores'],score,atol=2e-12,rtol=0)
                np.testing.assert_array_equal(r['supported'],support);np.testing.assert_array_equal(r['supporting_templates'],count)
            np.testing.assert_allclose(actual['one_way']['scores'],actual['reverse20']['scores'],atol=2e-12,rtol=0)

    def test_repeated_query_ties_all_retained_and_neutral(self):
        q=np.zeros((11,4));p=np.zeros((5,4));n=np.zeros((3,4))
        actual=reverse_supported_scores(q,p,n)
        for r in actual.values():
            np.testing.assert_array_equal(r['scores'],np.full(11,.5))
            self.assertTrue(r['supported'].all())
        # Never break tied query frames by earliest timestamp or query-row count.
        np.testing.assert_array_equal(actual['reverse1']['supporting_templates'],np.full(11,5))

    def test_less_similar_repetitions_do_not_borrow_template_support(self):
        q=np.array([[0.],[.2],[.4],[.6]])
        p=np.array([[0.],[.01],[-.01]]);n=np.array([[2.],[3.],[4.]])
        a=reverse_supported_scores(q,p,n,[1,3])
        self.assertTrue((a['one_way']['scores']>.9).all())
        np.testing.assert_array_equal(a['reverse1']['supported'],[True,False,False,False])
        np.testing.assert_array_equal(a['reverse1']['scores'][1:],0)
        np.testing.assert_array_equal(a['reverse3']['supported'],[True,True,True,False])

    def test_fixed_neighbor_count_no_single_template_boost(self):
        q=np.array([[0.],[1.],[2.]])
        p=np.array([[0.],[1.],[2.]]);n=np.array([[4.],[5.],[6.]])
        a=reverse_supported_scores(q,p,n,[1,3])
        # One exact positive per row is insufficient when the pooled k is three.
        self.assertFalse(a['reverse1']['supported'].any())
        np.testing.assert_array_equal(a['reverse1']['scores'],0)
        np.testing.assert_allclose(a['reverse3']['scores'],a['one_way']['scores'])

    def test_query_permutation_translation_and_short_banks(self):
        rng=np.random.default_rng(7);q=rng.normal(size=(8,3));p=rng.normal(size=(2,3));n=rng.normal(size=(1,3));order=np.array([4,2,6,7,0,1,5,3])
        a=reverse_supported_scores(q,p,n);b=reverse_supported_scores(q[order]+2,p+2,n+2)
        for name in a:
            np.testing.assert_allclose(a[name]['scores'][order],b[name]['scores'],atol=2e-12,rtol=0)
            np.testing.assert_array_equal(a[name]['supported'][order],b[name]['supported'])


if __name__=='__main__':unittest.main()
