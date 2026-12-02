"""Offline failure guards; no provider, no media extraction or model calls."""
import copy
import unittest
import run


class OutputGuards(unittest.TestCase):
    def setUp(self):
        self.manifest={'chunk_index':0,'jobs':[{'sample_index':i} for i in range(3)],'core_samples':[0,1,2],'overlap_samples':[]}
        self.output={'schema_version':'context-brief-event-output-v3','video_sha256':run.SOURCE_ID,'chunk_index':0,
          'observations':[{'sample_index':i,'stage':'plating','action':'transferring strips','object_appearance':'red strips','visibility':'observed','description':'Visible red strips are held above the bowl.'} for i in range(3)],
          'events':[{'first_sample':1,'last_sample':1,'kind':'transfer','evidence_samples':[1]}],
          'handoff':{'last_sample_index':2},'overlap_disagreements':[],'actual_model':None,'usage':None}

    def test_single_frame_event_is_valid(self):run.validate(self.output,self.manifest)
    def test_missing_observation_is_rejected(self):
        self.output['observations'].pop()
        with self.assertRaises(AssertionError):run.validate(self.output,self.manifest)
    def test_unseen_future_event_is_rejected(self):
        self.output['events'][0]['last_sample']=4
        with self.assertRaises(AssertionError):run.validate(self.output,self.manifest)
    def test_uncertain_frame_cannot_be_positive_event_evidence(self):
        self.output['observations'][1]['visibility']='uncertain'
        with self.assertRaises(AssertionError):run.validate(self.output,self.manifest)
    def test_wrong_video_is_rejected(self):
        self.output['video_sha256']='0'*64
        with self.assertRaises(AssertionError):run.validate(self.output,self.manifest)
    def test_self_reported_model_identity_is_rejected(self):
        self.output['actual_model']='guessed-from-menu'
        with self.assertRaises(AssertionError):run.validate(self.output,self.manifest)
    def test_handoff_cannot_skip_or_repeat_core_tail(self):
        self.output['handoff']['last_sample_index']=1
        with self.assertRaises(AssertionError):run.validate(self.output,self.manifest)


if __name__=='__main__':unittest.main()
