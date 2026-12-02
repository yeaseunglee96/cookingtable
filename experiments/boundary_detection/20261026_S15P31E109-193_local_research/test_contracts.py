"""Meaningful evaluator, deadline and candidate-boundary checks; no model calls."""
import unittest
import numpy as np
import run as r

class Contracts(unittest.TestCase):
    def test_matching_cardinality_and_duplicates(self):
        pairs=r.ev.match_boundaries([1,1,4],[1,3],1)
        self.assertEqual(len(pairs),2)
        self.assertEqual(len(r.ev.match_boundaries([], [1], 1)),0)
        self.assertEqual(len(r.ev.match_boundaries([1], [2.01], 1)),0)
    def test_short_event_not_suppressed_by_unbounded_nms(self):
        t=np.arange(7,dtype=float);v=np.array([0,.9,0,.8,0,.7,0])
        self.assertEqual(r.ev.peaks(t,v,np.ones(7,bool),.5,1),[1.,3.,5.])
    def test_candidate_cannot_inject_model_or_resource(self):
        cfg=r.read(r.H/'config.yaml');good=r.base_specs(cfg)[0]
        self.assertIsNotNone(r.valid_spec(good,cfg))
        self.assertIsNone(r.valid_spec(dict(good,command='create runpod'),cfg))
        self.assertIsNone(r.valid_spec(dict(good,features='test4'),cfg))
        self.assertIsNone(r.valid_spec(dict(good,steps=1000000),cfg))
    def test_precision_gate_does_not_accept_recall_collapse(self):
        cfg=r.read(r.H/'config.yaml')
        def row(p,rec,f):return {'selection':{'micro':{'3':{'precision':p,'recall':rec,'f1':f}}},'speed':{'cached_head_rtf':.01}}
        self.assertGreater(r.candidate_rank(row(.65,.5,.565),cfg),r.candidate_rank(row(.99,.01,.0198),cfg))
        self.assertGreater(r.candidate_rank(row(.65,.5,.565),cfg),r.candidate_rank(row(.59,.99,.74),cfg))

if __name__=='__main__':unittest.main()
