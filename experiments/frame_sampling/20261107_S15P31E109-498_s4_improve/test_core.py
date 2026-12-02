import unittest
from core import chunks,grounded,missing_critical,unsupported_clauses,stitch
class S4CoreTests(unittest.TestCase):
 def row(self,t,verb,obj):return dict(t=t,verb=verb,object=obj,state='',visibility='observed')
 def test_shifted_core_has_no_gap_or_duplicate(self):
  rows=[self.row(t,'stir','pot') for t in range(0,789,3)]
  for off in [0,120]:self.assertEqual([t for c in chunks(rows,789,off) for t in c['times']],list(range(0,789,3)))
 def test_late_short_addition_survives_utensils(self):
  rows=[self.row(i*3,'place',x) for i,x in enumerate(['bowl','plate','knife','cloth','pot'])]+[self.row(21,'add','noodles')]
  self.assertIn('add noodles',grounded(rows,0,24))
 def test_reach_spice_is_not_seasoning(self):
  c={'start':0,'end':6,'rows':[self.row(0,'reach','spice')]};v={'first_step':'season noodles','boundaries':[]}
  self.assertEqual(missing_critical(c,v),[]);self.assertEqual(unsupported_clauses(c,v),['season noodles'])
 def test_continuation_keeps_late_pour(self):
  c1={'start':0,'times':[0,3]};c2={'start':240,'times':[240,243]};x=stitch([(c1,{'first_step':'stir eggs','continues_previous':False,'boundaries':[]}),(c2,{'first_step':'pour bowl','continues_previous':True,'boundaries':[]})],246)
  self.assertEqual(len(x['steps']),1);self.assertIn('pour bowl',x['steps'][0]['step'])

class FeedbackPolicyTests(unittest.TestCase):
 def test_absent_original_never_loops_in_clip(self):
  from feedback_policy import route_gap
  self.assertEqual(route_gap(in_s3=False,inside_clip=False,source_available=False),'unknown_outside_available_media')
 def test_supported_fact_only_retries_s4_once(self):
  from feedback_policy import route_gap
  self.assertEqual(route_gap(in_s3=True,inside_clip=True,source_available=True),'retry_same_s4_once')
  self.assertEqual(route_gap(in_s3=True,inside_clip=True,source_available=True,s4_retries=1),'retain_unresolved_summary_gap')
 def test_gap_window_uses_original_offset(self):
  from feedback_policy import to_original_time
  self.assertEqual(to_original_time(345,362.5),707.5)
 def test_fact_in_wrong_disjoint_phase_does_not_match(self):
  from content_metrics import support
  recipe={'steps':[{'start':0,'end':30,'step':'add noodles'},{'start':30,'end':100,'step':'stir pot'}]}
  rows=[dict(t=90,verb='add',object='noodles',visibility='observed')]
  self.assertEqual(support(recipe,rows)['matched'],0)

class PreservationTests(unittest.TestCase):
 def test_preserves_boundaries_and_original_wording(self):
  from preserve import enrich
  base={'steps':[{'start':0,'end':12,'step':'stir bowl'}]}
  rows=[dict(t=3,verb='add',object='noodles',visibility='observed'),dict(t=9,verb='arrange',object='plate',visibility='observed')]
  out=enrich(base,rows)
  self.assertEqual(base['steps'][0]['step'],'stir bowl')
  self.assertTrue(out['steps'][0]['step'].startswith('stir bowl'))
  self.assertEqual((out['steps'][0]['start'],out['steps'][0]['end']),(0,12))
  self.assertEqual(out['steps'][0]['evidence_additions'][0]['observed_times'],[3])
  self.assertIn('arrange plate',out['steps'][0]['step'])
 def test_model_suggestion_does_not_invent_seasoning(self):
  from preserve import enrich
  base={'steps':[{'start':0,'end':12,'step':'stir bowl'}]}
  rows=[dict(t=3,verb='add',object='noodles',visibility='observed'),dict(t=9,verb='reach',object='spice',visibility='observed')]
  content={'steps':[{'start':0,'end':12,'step':'season noodles; add noodles'}]}
  text=enrich(base,rows,content)['steps'][0]['step']
  self.assertIn('add noodles',text);self.assertNotIn('season noodles',text)

class NonfoodPreparationTests(unittest.TestCase):
 def test_cloth_press_is_not_added_as_food_preparation(self):
  from preserve import enrich
  base={'steps':[{'start':0,'end':6,'step':'stir eggs'}]}
  rows=[dict(t=3,verb='press_food',object='cloth',visibility='observed')]
  out=enrich(base,rows)['steps'][0]
  self.assertEqual(out['step'],'stir eggs');self.assertEqual(len(out['excluded_candidates']),1)

if __name__=='__main__':unittest.main()
