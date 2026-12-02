"""Reject the premature merging which prompted the user's correction."""
import unittest
import repetition_pilot as pilot


class PhaseGuards(unittest.TestCase):
    def setUp(self):
        phases=['ladle_fill','pour','return','ladle_fill']
        self.manifest={'jobs':[{'sample_index':i} for i in range(22,26)]}
        self.output={'schema_version':'context-action-occurrences-v4','video_sha256':pilot.base.SOURCE_ID,'chunk_index':0,
          'observations':[{'sample_index':i,'phase':p,'visibility':'observed','stage':'plating','action':p,'description':'Visible action'} for i,p in zip(range(22,26),phases)],
          'events':[{'occurrence_id':n,'first_sample':i,'last_sample':i,'kind':'transfer','phase':p,'evidence_samples':[i]} for n,(i,p) in enumerate(zip(range(22,26),phases),1)],
          'handoff':{'last_sample_index':25},'actual_model':None,'usage':None}
    def test_repeated_fill_after_intervening_phase_keeps_distinct_id(self):pilot.validate(self.output,self.manifest)
    def test_one_material_episode_cannot_span_different_phases(self):
        self.output['events']=[{'occurrence_id':1,'first_sample':22,'last_sample':25,'kind':'transfer','phase':'ladle_fill','evidence_samples':[22,23,24,25]}]
        with self.assertRaises(AssertionError):pilot.validate(self.output,self.manifest)
    def test_missing_repetition_is_rejected(self):
        self.output['events'].pop()
        with self.assertRaises(AssertionError):pilot.validate(self.output,self.manifest)
    def test_reused_occurrence_id_is_rejected(self):
        self.output['events'][-1]['occurrence_id']=1
        with self.assertRaises(AssertionError):pilot.validate(self.output,self.manifest)
    def test_uncertain_frame_cannot_be_forced_into_action(self):
        self.output['observations'][0]['visibility']='uncertain'
        with self.assertRaises(AssertionError):pilot.validate(self.output,self.manifest)


if __name__=='__main__':unittest.main()
