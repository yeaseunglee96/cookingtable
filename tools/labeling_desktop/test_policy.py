"""No model calls; convention provenance, short events and boundary agreement."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from core import Document, MODEL, THINKING, PROMPT_VERSION, segment, merge_samples
from policy import POLICY_VERSION, compare_boundaries, load_reference


class RecipeConvention(unittest.TestCase):
    def test_short_additions_and_heat_events_are_never_duration_filtered(self):
        labels=['Cooking onions']*6+['Adding bacon','Adding garlic','Cooking ingredients','Adjusting heat','Cooking ingredients']
        samples={str(i):dict(label=label,description=f'full observation {i}') for i,label in enumerate(labels)}
        original=copy.deepcopy(samples);rows=merge_samples(samples,10.2)
        self.assertEqual([r['label'] for r in rows],['Cooking onions','Adding bacon','Adding garlic','Cooking ingredients','Adjusting heat','Cooking ingredients'])
        self.assertEqual(rows[0]['end_s'],6)
        self.assertAlmostEqual(rows[-1]['end_s']-rows[-1]['start_s'],.2)
        self.assertEqual(samples,original)
        self.assertFalse(any(r['reviewed'] for r in rows))

    def test_old_reviewed_labels_keep_old_policy_until_explicit_adoption(self):
        d=Document(2,30,'a'*64);d.author='tester';d.completed=True
        d.segments=[segment(0,1,'Frying',True),segment(1,2,'Stirring',True)]
        saved=d.to_dict();saved.update(prompt_version='cooking-second-description-en-v3',samples={'0':dict(label='Frying',description='original')},model=MODEL,thinking_level=THINKING)
        d.restore(saved);before=copy.deepcopy(d.segments)
        self.assertTrue(d.completed);self.assertEqual(d.segments,before)
        self.assertIsNone(d.submission({})['provenance']['annotation_policy'])
        d.adopt_policy()
        self.assertEqual([r['label'] for r in d.segments],['Frying','Stirring'])
        self.assertFalse(d.completed);self.assertFalse(any(r['reviewed'] for r in d.segments))
        self.assertEqual(d.annotation_source['annotation_policy'],POLICY_VERSION)
        d.undo();self.assertEqual(d.segments,before);self.assertTrue(d.completed)
        self.assertNotIn('annotation_policy',d.annotation_source)
        self.assertEqual(d.analysis_history[0]['samples'],saved['samples'])

    def test_new_draft_exports_convention_only_after_human_review(self):
        d=Document(2,30,'a'*64);d.samples={'0':dict(label='Cooking onions'),'1':dict(label='Adding salt')};d.apply_ai();d.author='tester'
        self.assertEqual(d.annotation_source['annotation_policy'],POLICY_VERSION)
        with self.assertRaises(ValueError):d.submission({})
        for r in d.segments:r['reviewed']=True
        data=d.submission({})
        self.assertEqual(data['provenance']['annotation_policy'],POLICY_VERSION)
        self.assertEqual(data['provenance']['prompt_version'],PROMPT_VERSION)
        restored=Document(2,30,d.sha);restored.restore(d.to_dict())
        self.assertEqual(restored.annotation_source,d.annotation_source)

    def test_one_boundary_cannot_match_multiple_annotations(self):
        a=[segment(0,4,'cook'),segment(4,10,'add')]
        b=[segment(0,3.8,'cook'),segment(3.8,4.2,'add'),segment(4.2,10,'cook')]
        original=copy.deepcopy((a,b));result=compare_boundaries(a,b,.5)
        self.assertEqual(len(result['matches']),1);self.assertEqual(len(result['reference_only']),1)
        self.assertEqual(result['status'],'comparison_only_not_consensus')
        self.assertEqual((a,b),original)
        b[0]['label']='different phase'
        self.assertFalse(compare_boundaries(a,b,.5)['matches'][0]['labels_equal'])
        self.assertEqual(len(compare_boundaries(a,b,.1)['matches']),0)

    def test_wrong_video_and_partial_reference_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'labels.json';d=Document(2,30,'b'*64);d.segments=[segment(0,2,'cook')]
            file.write_text(json.dumps(d.to_dict()),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'SHA256'):load_reference(file,'a'*64,2)
            file=Path(tmp)/'labels.csv';file.write_text('start_s,end_s,label\n0,1,cook\n',encoding='utf8')
            with self.assertRaises(ValueError):load_reference(file,'a'*64,2)
            file.write_text('start_s,end_s,label\n0,2,cook\n',encoding='utf8')
            rows,policy,identity=load_reference(file,'a'*64,2)
            self.assertIsNone(policy);self.assertEqual(identity,'user_confirmed_csv')
            self.assertEqual(rows[0]['label'],'cook')


if __name__=='__main__':unittest.main()
