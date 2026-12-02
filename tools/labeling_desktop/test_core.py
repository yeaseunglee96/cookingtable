import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).parent))
from core import Document,merge_samples,segment,validate,MODEL,THINKING,PROMPT_VERSION


class TimelineState(unittest.TestCase):
    def doc(self):
        d=Document(10,30,'a'*64);d.segments=[segment(0,5,'볶기',True),segment(5,10,'담기',True)];return d
    def test_rolling_boundary_preserves_partition_and_invalidates_review(self):
        d=self.doc();d.checkpoint();d.boundary(0,'end',6.2)
        self.assertEqual(d.segments[0]['end_s'],d.segments[1]['start_s']);self.assertFalse(d.segments[1]['reviewed']);validate(d.segments,10)
        d.undo();self.assertEqual(d.segments[0]['end_s'],5);d.redo();self.assertEqual(d.segments[0]['end_s'],6.2)
    def test_handles_cannot_cross_neighbors(self):
        d=self.doc();d.boundary(0,'end',100);validate(d.segments,10);self.assertLess(d.segments[0]['end_s'],10)
        d.boundary(1,'start',-100);validate(d.segments,10);self.assertGreater(d.segments[1]['start_s'],0)
    def test_merge_ignores_legacy_uncertainty_but_preserves_unanalysed_gap(self):
        rows=merge_samples({'0':{'label':'볶기','uncertain':False},'1':{'label':'볶기','uncertain':True},'3':{'label':'볶기'}},4.2)
        self.assertEqual(rows[0]['end_s'],2);self.assertEqual(rows[1]['label'],'Analysis pending');self.assertNotIn('uncertain',rows[1]);self.assertEqual(rows[-1]['end_s'],4.2)
    def test_unchanged_boundaries_do_not_invalidate_any_review(self):
        d=self.doc();d.completed=True
        d.boundary(0,'start',0);d.boundary(0,'end',5)
        self.assertTrue(all(s['reviewed'] for s in d.segments));self.assertTrue(d.completed)
    def test_old_cache_is_archived_without_changing_human_edits_or_provenance(self):
        old=self.doc();old.author='tester';old.samples={'0':dict(label='볶기',uncertain=True,reason='old observation')}
        old.segments[0].update(notes='preserve old note',uncertain=True)
        saved=old.to_dict();saved['prompt_version']='cooking-second-v1';saved['annotation_source']=None
        restored=self.doc();restored.restore(saved)
        self.assertEqual(restored.samples,{})
        self.assertEqual(restored.analysis_history[0]['samples'],old.samples)
        self.assertEqual(restored.analysis_history[0]['segments'],old.segments)
        self.assertEqual(restored.segments,old.segments)
        submitted=restored.submission({})
        self.assertEqual(submitted['provenance']['prompt_version'],'cooking-second-v1')
        self.assertEqual(submitted['provenance']['ai_evidence'],old.samples)
        again=self.doc();again.restore(restored.to_dict())
        self.assertEqual(len(again.analysis_history),1)
        again.samples={'0':dict(label='고형물 넣기',description='new observation')};again.apply_ai()
        self.assertEqual(again.annotation_source['prompt_version'],PROMPT_VERSION)
        again.undo();self.assertEqual(again.annotation_source['prompt_version'],'cooking-second-v1')
    def test_split_keeps_ids_and_undo(self):
        d=self.doc();original=d.segments[0]['id'];d.split(0,2)
        self.assertEqual(d.segments[0]['id'],original);self.assertNotEqual(d.segments[1]['id'],original);validate(d.segments,10);d.undo();self.assertEqual(len(d.segments),2)
    def test_translation_provenance_survives_save_and_submission(self):
        d=self.doc();d.author='tester'
        d.annotation_source=dict(annotator_type='human_reviewed_ai',model=MODEL,thinking_level=THINKING,
            prompt_version='cooking-second-v1',output_language='en',translation_id='translation-1')
        d.translation_history=[dict(translation_id='translation-1',model='gpt-6-luna',source_language='ko',target_language='en',source_archive='originals/')]
        d.analysis_history=[dict(model=MODEL,thinking_level=THINKING,prompt_version='cooking-second-v1',samples={'0':dict(label='Waiting',reason='An empty pan is on the stove.',translation_id='translation-1')})]
        restored=self.doc();restored.restore(d.to_dict());submitted=restored.submission({})
        self.assertEqual(submitted['provenance']['translation_history'],d.translation_history)
        self.assertEqual(submitted['provenance']['translation_id'],'translation-1')
        self.assertEqual(submitted['provenance']['output_language'],'en')
        self.assertEqual(submitted['provenance']['ai_evidence'],d.analysis_history[0]['samples'])
    def test_ai_proposals_are_not_human_labels(self):
        d=self.doc();d.samples={'0':{'label':'볶기'}};d.apply_ai();d.author='tester'
        with self.assertRaises(ValueError):d.submission({})
        self.assertEqual(len(d.ai_segments),2)
    def test_reviewed_ai_json_preserves_provenance(self):
        d=self.doc();d.author='tester';d.samples={str(i):{'label':'볶기'} for i in range(10)};d.calls=1;d.apply_ai()
        for row in d.segments:row['reviewed']=True
        data=d.submission({});self.assertEqual(data['provenance']['annotator_type'],'human_reviewed_ai');self.assertEqual(data['provenance']['model_calls'],1)
    def test_imported_cache_does_not_reclassify_human_labels(self):
        d=self.doc();d.author='tester';d.configure_analysis(2,'terminal','test-terminal',None)
        d.samples={'0':dict(label='Different draft',description='Not applied yet.')}
        data=d.submission({})
        self.assertEqual(data['provenance']['annotator_type'],'human')
        self.assertIsNone(data['provenance']['model']);self.assertEqual(data['provenance']['ai_evidence'],{})
    def test_csv_unicode_roundtrip_and_restore(self):
        d=self.doc();d.author='tester'
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'labels_tester.csv';d.export_csv(file);e=Document(10,30,'a'*64);e.import_csv(file)
            self.assertEqual(e.segments[0]['label'],'볶기');self.assertFalse(e.segments[0]['reviewed'])
        saved=d.to_dict();e=Document(10,30,'a'*64);e.restore(saved);self.assertEqual(e.author,'tester')
        with self.assertRaises(ValueError):Document(10,30,'b'*64).restore(saved)
    def test_collector_accepts_only_reviewed_desktop_ai(self):
        spec=importlib.util.spec_from_file_location('collector',Path(__file__).parents[1]/'personal_labeling/collect.py');collector=importlib.util.module_from_spec(spec);spec.loader.exec_module(collector)
        v=collector.load_registry()['videos'][0];d=Document(v['duration_s'],v['fps'],v['sha256']);d.author='tester';d.segments=[segment(0,1,'볶기',True)];d.samples={'0':{'label':'볶기'}};d.calls=1
        data=d.submission({**v,'nominal_fps':v['fps']});self.assertEqual(len(collector.validate_document(data,collector.load_registry())),1)
        data['videos'][0]['annotation']['segments'][0]['reviewed']=False
        with self.assertRaises(ValueError):collector.validate_document(data,collector.load_registry())

    def test_collector_requires_review_for_declared_terminal_model(self):
        spec=importlib.util.spec_from_file_location('collector',Path(__file__).parents[1]/'personal_labeling/collect.py');collector=importlib.util.module_from_spec(spec);spec.loader.exec_module(collector)
        registry=collector.load_registry();v=registry['videos'][0]
        d=Document(v['duration_s'],v['fps'],v['sha256']);d.configure_analysis(2,'terminal','test-terminal-model',None)
        d.samples={'0':dict(label='Cooking',description='Visible contents.',backend='terminal',model='test-terminal-model')}
        d.apply_ai();d.author='tester';d.segments=[segment(0,1,'Cooking',True)]
        data=d.submission({**v,'nominal_fps':v['fps']})
        self.assertEqual(len(collector.validate_document(data,registry)),1)
        data['videos'][0]['annotation']['segments'][0]['reviewed']=False
        with self.assertRaises(ValueError):collector.validate_document(data,registry)


if __name__=='__main__':unittest.main()
