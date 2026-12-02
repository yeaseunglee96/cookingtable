import unittest
import numpy as np
from activity_search import activity_events,slope_events


class ActivityTests(unittest.TestCase):
    def test_active_interval_has_onset_and_offset(self):
        x=np.array([0,0,0,4,4,4,0,0,0,0],float)
        np.testing.assert_allclose(activity_events(x,5,0,.65,.5,0,.5,'both',0),[1.5,3.])

    def test_short_quiet_gap_can_be_bridged(self):
        x=np.array([0,0,4,4,0,4,4,0,0],float)
        t=activity_events(x,4.5,0,.65,.5,.5,.5,'both',0)
        np.testing.assert_allclose(t,[1,3.5])

    def test_flat_activity_does_not_create_interior_fake_events(self):
        np.testing.assert_allclose(activity_events(np.zeros(10),5,0,.65,.5,0,.5,'both',0),[])

    def test_peak_sides_differ_from_center(self):
        x=np.array([0,0,1,2,4,2,1,0,0],float)
        center=slope_events(x,4.5,.5,.5,'peak',0)
        left=slope_events(x,4.5,.5,.5,'left50',0)
        right=slope_events(x,4.5,.5,.5,'right50',0)
        self.assertLess(left[0],center[0]);self.assertGreater(right[0],center[0])


if __name__=='__main__':unittest.main()
