"""Grouping must retain short events, original evidence, review state and undo."""
import copy
from pathlib import Path
import tempfile
import unittest
from core import Document,segment
from grouping import propose


class StageGroups(unittest.TestCase):
    def doc(self,labels):
        d=Document(len(labels),30,'a'*64);d.author='tester';d.completed=True
        d.segments=[segment(i,i+1,label,True) for i,label in enumerate(labels)]
        d.ai_segments=copy.deepcopy(d.segments);d.samples={'0':dict(label=labels[0],description='Full original observation.')}
        return d

    def test_synonyms_forms_and_generic_labels_group_without_modifying_preview(self):
        d=self.doc(['Sautéing chopped onions','Stirring onions','Frying onions','Mixing ingredients'])
        before=copy.deepcopy(d.to_dict());groups=propose(d.segments)
        self.assertEqual(len(groups),1);self.assertEqual(groups[0]['label'],'Cooking onions')
        self.assertEqual(d.to_dict(),before)
        d.group_stages(groups)
        self.assertEqual(len(d.segments),1);self.assertEqual((d.segments[0]['start_s'],d.segments[0]['end_s']),(0,4))
        self.assertEqual(d.segments[0]['grouping_provenance']['source_segments'],before['segments'])
        self.assertEqual(d.ai_segments,before['ai_segments']);self.assertEqual(d.samples,before['samples'])
        self.assertFalse(d.completed);self.assertFalse(d.segments[0]['reviewed'])
        d.undo();self.assertEqual(d.to_dict(),before)
        d.redo();self.assertEqual(len(d.segments),1)
        restored=Document(4,30,d.sha);restored.restore(d.to_dict())
        self.assertEqual(restored.segments,d.segments)
        with self.assertRaises(ValueError):d.submission({})
        d.segments[0]['reviewed']=True
        self.assertEqual(d.submission({})['videos'][0]['annotation']['segments'][0]['grouping_provenance']['source_segments'],before['segments'])

    def test_short_events_and_unrelated_methods_are_hard_barriers(self):
        for event in ['Adding rice','Adding garlic','Pouring broth','Adding seasoning','Removing ingredients',
                      'Operating stove','Turning off stove','Turning off oven','Turning oven off','Turning down','Adjusting heat','Opening lid','Closing lid',
                      'Simmering ingredients','Deep-frying ingredients','Pan-frying ingredients','Frying ingredients over low heat',
                      'Frying without oil','Stirring in rice','Mixing in seasoning','Tossing rice into pan',
                      'Wiping stovetop','Analysis pending','Unlabeled','Mystery action','쌀 투입','불 끄기','재료 넣고 볶기']:
            with self.subTest(event=event):
                d=self.doc(['Frying ingredients','Stirring ingredients',event,'Mixing ingredients','Stir-frying ingredients'])
                d.segments[2]['end_s']=2.01;d.segments[3]['start_s']=2.01
                before=copy.deepcopy(d.segments[2]);d.group_stages(propose(d.segments))
                self.assertEqual(len(d.segments),3);self.assertEqual(d.segments[1],before)
                self.assertTrue(d.segments[1]['reviewed']);self.assertAlmostEqual(d.segments[1]['end_s']-d.segments[1]['start_s'],.01)

    def test_different_ingredients_gaps_and_generic_bridge_are_not_collapsed(self):
        d=self.doc(['Frying onions','Stirring ingredients','Frying rice','Mixing rice'])
        groups=propose(d.segments);self.assertEqual(len(groups),2)
        self.assertEqual([g['label'] for g in groups],['Cooking onions','Cooking rice'])
        d.segments[1]['start_s']=1.01;self.assertFalse(any(g['start_s']==0 for g in propose(d.segments)))
        d=self.doc(['Stirring onions','Mixing onions']);self.assertEqual(propose(d.segments)[0]['label'],'Mixing onions')
        d=self.doc(['볶기','젓기','쌀 투입','볶기','섞기']);self.assertEqual(len(propose(d.segments)),2)

    def test_selection_custom_name_and_stale_preview_are_atomic(self):
        d=self.doc(['Frying onions','Stirring onions','Adding rice','Frying rice','Stirring rice'])
        groups=propose(d.segments);groups[0]['label']='Cooking onion mixture';before=copy.deepcopy(d.segments)
        d.group_stages(groups[:1]);self.assertEqual(len(d.segments),4)
        self.assertEqual(d.segments[0]['label'],'Cooking onion mixture');self.assertEqual(d.segments[1:],before[2:])
        d.undo();stale=propose(d.segments);d.segments[0]['label']='Adding oil';before=copy.deepcopy(d.to_dict())
        with self.assertRaises(ValueError):d.group_stages(stale)
        self.assertEqual(d.to_dict(),before)
        d=self.doc(['Frying onions','Stirring onions']);groups=propose(d.segments);groups[0]['label']=' '
        with self.assertRaises(ValueError):d.group_stages(groups)
        self.assertTrue(d.completed)


if __name__=='__main__':unittest.main()
