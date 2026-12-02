import itertools
import unittest
import numpy as np
from verify_calibrated_selection import optimum


class SelectionOptimumTests(unittest.TestCase):
    def test_against_all_subsets(self):
        rng=np.random.default_rng(90)
        for repeat in range(30):
            t=np.unique(rng.integers(0,100,8))/4;u=rng.uniform(-.3,.5,len(t))
            for spacing,cap in itertools.product([.5,2,5],[None,0,1,3]):
                expected=0.
                for flags in itertools.product([False,True],repeat=len(t)):
                    selected=t[list(flags)]
                    if cap is not None and len(selected)>cap:continue
                    if len(selected)>1 and min(np.diff(selected))<spacing:continue
                    expected=max(expected,float(u[list(flags)].sum()))
                self.assertAlmostEqual(optimum(t,u,spacing,cap),expected,places=12)


if __name__=='__main__':unittest.main()
