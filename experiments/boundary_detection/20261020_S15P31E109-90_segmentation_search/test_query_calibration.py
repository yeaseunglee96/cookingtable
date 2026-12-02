import unittest
import numpy as np
from query_calibration import time_rank


class TimeRankTests(unittest.TestCase):
    def test_flat_midrank_no_artificial_peak(self):
        for method in ['global','local10','local30']:
            np.testing.assert_array_equal(time_rank([.25,1,5,10],[.4]*4,method),[.5]*4)

    def test_uniform_time_not_candidate_multiplicity(self):
        for method in ['global','local10','local30']:
            sparse=time_rank([0,10],[0,1],method)
            dense=time_rank([0,.25,.5,.75,1,10],[0,.025,.05,.075,.1,1],method)
            np.testing.assert_allclose(sparse,dense[[0,-1]])

    def test_local_start_end_clip_and_ties(self):
        anchors=np.arange(161)/4;scores=np.where(anchors<20,.2,.8)
        for method,radius in [('local10',5),('local30',15)]:
            expected=[]
            for t,s in zip(anchors,scores):
                sample=scores[abs(anchors-t)<=radius]
                expected.append(sum(1 if x<s else .5 if x==s else 0 for x in sample)/len(sample))
            np.testing.assert_array_equal(time_rank(anchors,scores,method),expected)

    def test_global_affine_scale(self):
        x=np.arange(80)/4;y=np.sin(x)
        np.testing.assert_array_equal(time_rank(x,y,'global'),time_rank(x,3*y+2,'global'))


if __name__=='__main__':unittest.main()
