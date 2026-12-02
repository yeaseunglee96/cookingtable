from fractions import Fraction
import itertools
import random
import unittest
from hybrid_routing_bounds import fractional_route,count_dp_route


class RoutingBoundTests(unittest.TestCase):
    def test_exhaustive_random_routing(self):
        rng=random.Random(5401)
        for _ in range(50):
            videos=[]
            for i in range(rng.randint(1,5)):
                refs=rng.randint(1,9);video={}
                for name in ['a','b','c'][:rng.randint(2,3)]:
                    pred=rng.randint(0,15);video[name]=dict(tp=rng.randint(0,min(pred,refs)),n_pred=pred,n_ref=refs)
                videos.append(video)
            total=sum(next(iter(v.values()))['n_ref'] for v in videos)
            exhaustive=max(Fraction(2*sum(v[k]['tp'] for v,k in zip(videos,keys)),sum(v[k]['n_pred'] for v,k in zip(videos,keys))+total)
                           for keys in itertools.product(*(sorted(v) for v in videos)))
            a=fractional_route(videos);b=count_dp_route(videos)
            self.assertEqual(a['f1'],exhaustive);self.assertEqual(b['f1'],exhaustive)
            self.assertEqual(a['history'][-1]['integer_residual'],0)

    def test_per_video_f1_is_not_global_micro_optimum(self):
        videos=[dict(a=dict(tp=1,n_pred=1,n_ref=10),b=dict(tp=8,n_pred=80,n_ref=10)),
                dict(a=dict(tp=0,n_pred=0,n_ref=10),b=dict(tp=0,n_pred=0,n_ref=10))]
        self.assertGreater(Fraction(2,11),Fraction(16,90))
        self.assertEqual(fractional_route(videos)['choices'][0],'b')
        self.assertEqual(count_dp_route(videos)['f1'],Fraction(16,100))

    def test_zero_tp_and_invalid_inputs(self):
        videos=[dict(a=dict(tp=0,n_pred=0,n_ref=4),b=dict(tp=0,n_pred=8,n_ref=4))]
        self.assertEqual(fractional_route(videos)['f1'],0);self.assertEqual(count_dp_route(videos)['f1'],0)
        with self.assertRaises(AssertionError):fractional_route([dict(a=dict(tp=2,n_pred=1,n_ref=4))])


if __name__=='__main__':unittest.main()
