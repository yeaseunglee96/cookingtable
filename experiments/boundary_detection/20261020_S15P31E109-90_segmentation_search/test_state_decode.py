import itertools
import unittest
import numpy as np
from state_decode import decode


class DecodeTests(unittest.TestCase):
    def test_exact_objective_matches_exhaustive_paths(self):
        rng=np.random.default_rng(3);e=rng.normal(size=(7,3));penalty=.4
        for dwell in [1,2,3]:
            best=-np.inf
            for path in itertools.product(range(3),repeat=len(e)):
                changes=np.r_[0,np.flatnonzero(np.diff(path))+1,len(e)]
                if np.any(np.diff(changes)<dwell):continue
                value=sum(e[t,s] for t,s in enumerate(path))-penalty*(len(changes)-2);best=max(best,value)
            p=decode(e,penalty,dwell);value=e[np.arange(len(e)),p].sum()-penalty*np.count_nonzero(np.diff(p))
            self.assertAlmostEqual(value,best,places=10)

    def test_large_penalty_stops_short_spike(self):
        e=np.zeros((9,2));e[:,0]=1;e[4]=[0,2]
        self.assertEqual(np.count_nonzero(np.diff(decode(e,3))),0)


if __name__=='__main__':unittest.main()
