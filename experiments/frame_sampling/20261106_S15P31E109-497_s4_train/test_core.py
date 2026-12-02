"""긴 영상 후반·짧은 영상·코어 경계·일대일 매칭 회귀 검증."""
import unittest
from core import chunks,prompt,stitch,target
from score import metric
class Contract(unittest.TestCase):
 def test_long_tail_and_continuation(self):
  rows=[{'t':t,'verb':'pour' if t==477 else 'stir','object':'bowl','state':'','visibility':'observed'} for t in range(0,1001,3)]
  cc=list(chunks(rows,1001));self.assertEqual(sum(len(c['times']) for c in cc),len(rows));self.assertIn('477',prompt(cc[1]));r=stitch([(c,{'continues_previous':True,'first_step':'stir bowl','boundaries':[]}) for c in cc],1001);self.assertEqual([{k:v for k,v in s.items() if k!='summary_parts'} for s in r['steps']],[{'start':0,'step':'stir bowl','source':'core_first','end':1001}]);self.assertEqual(len(r['steps'][0]['summary_parts']),5);self.assertEqual(r['seams_merged'],[240,480,720,960])
 def test_collision_records_all_originals(self):
  rows=[{'t':t,'verb':'stir','object':'bowl','visibility':'observed'} for t in [0,3,6]];c=next(chunks(rows,9));ref={'steps':[{'start':0,'end':2,'step':'secret unsupported chicken'},{'start':2,'end':4,'step':'salt'},{'start':4,'end':9,'step':'cook'}]};v,a=target(c,ref,rows);self.assertEqual(len(v['boundaries']),1);self.assertEqual(len(a),2);self.assertNotIn('chicken',str(v));self.assertNotIn('salt',str(v))
 def test_bad_boundary_rejected(self):
  c=next(chunks([{'t':0},{'t':3}],6))
  with self.assertRaises(ValueError):stitch([(c,{'continues_previous':False,'first_step':'mix','boundaries':[{'start':1,'step':'add'}]})],6)
 def test_duplicate_order_preserves_raw_and_unique_times(self):
  c=next(chunks([{'t':0},{'t':3},{'t':6},{'t':9}],12));v={'continues_previous':False,'first_step':'mix','boundaries':[{'start':6,'step':'stir'},{'start':3,'step':'add'},{'start':6,'step':'stir again'}]};r=stitch([(c,v)],12)
  self.assertEqual([x['start'] for x in r['steps']],[0,3,6]);self.assertEqual(r['raw_boundary_starts'],[6,3,6]);self.assertFalse(r['raw_contract_valid']);self.assertEqual(r['normalization'][0]['duplicates_removed'],1);self.assertEqual(metric([6,3,6],[3,6],0)['predicted'],3)
 def test_continuation_summary_preserves_late_pour(self):
  cc=list(chunks([{'t':t} for t in range(0,480,3)],480));parts=[(cc[0],{'continues_previous':False,'first_step':'stir eggs','boundaries':[]}),(cc[1],{'continues_previous':True,'first_step':'stir eggs; pour bowl','boundaries':[]})];r=stitch(parts,480)
  self.assertEqual(len(r['steps']),1);self.assertEqual(r['steps'][0]['start'],0);self.assertEqual(r['steps'][0]['end'],480);self.assertEqual(r['steps'][0]['step'],'stir eggs; pour bowl');self.assertEqual(len(r['steps'][0]['summary_parts']),2)
 def test_matching_does_not_double_count(self):
  self.assertEqual(metric([10,11],[10],2)['matched'],1)
if __name__=='__main__':unittest.main()
