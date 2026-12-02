import unittest
from late_fusion import proposal_events,pick


class FusionTests(unittest.TestCase):
    def test_identical_sources_cannot_double_vote(self):
        events,distinct=proposal_events([('a',[1,4]),('alias',[1,4]),('b',[2,5])],.1)
        self.assertEqual(distinct,2);self.assertTrue(all(e['votes']==1 for e in events))

    def test_multiple_events_from_one_source_are_one_vote(self):
        events,distinct=proposal_events([('a',[1,1.1,1.2]),('b',[1.05])],.3)
        self.assertEqual(max(e['votes'] for e in events),2)

    def test_complete_span_and_spacing(self):
        events,_=proposal_events([('a',[1,2,3]),('b',[1.5,2.5,3.5])],.5)
        self.assertTrue(all(e['spread']<=1+1e-9 for e in events))
        times,chosen=pick(events,'median',2,1,0,5)
        self.assertTrue(all(b-a>=1-1e-9 for a,b in zip(times[:-1],times[1:])))


if __name__=='__main__':unittest.main()
