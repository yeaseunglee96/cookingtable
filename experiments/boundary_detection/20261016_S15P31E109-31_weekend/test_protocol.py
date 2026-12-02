"""Tests protect evaluation semantics and equal budgets, not detector formulas."""
import unittest
import csv,json
import numpy as np
import run
class ProtocolTests(unittest.TestCase):
    def test_recorded_input_paths_resolve_after_dataset_migration(self):
        protocol=json.loads((run.HERE/'runs/20261016_initial/protocol.json').read_text(encoding='utf-8'))
        self.assertEqual(len(protocol['inputs']),13)
        for item in protocol['inputs']:
            with self.subTest(video=item['id']):
                self.assertTrue(run.input_path(item['video']).is_file())
                self.assertEqual(run.sha(run.ROOT/item['label']),item['label_sha256'])
                self.assertTrue(run.load_reference(run.ROOT/item['label'])[0])
    def test_dataset_manifest_joins_labels_to_originals(self):
        with (run.ROOT/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as stream:
            records=list(csv.DictReader(stream))
        candidates={p:(review,video) for p,review,video in run.reference_candidates()}
        for record in records:
            with self.subTest(video=record['video_id']):
                self.assertEqual(candidates[run.input_path(record['annotation_path'])],
                    (run.input_path(record['review_path']),run.input_path(record['path'])))
    def test_matching_maximum_cardinality(self):
        # Nearest-pair greedy would take (1,1), then lose the second match.
        pairs,_=run.match([0,1],[1,2],1)
        self.assertEqual(len(pairs),2)
    def test_no_double_credit(self):
        pairs,_=run.match([1],[.9,1.1],.5)
        self.assertEqual(len(pairs),1)
    def test_exact_budget_and_guard(self):
        for b in [25,50,100]:
            s=run.select_frames(list(range(10,190,8)),200,b)
            self.assertEqual(len(s),b)
            self.assertTrue(set(range(0,200,20))<=set(s))
    def test_boundary_requires_both_sides(self):
        seg=[dict(start_s=0,end_s=2,label='Adding oil',category='addition_labelled_stage')]
        r=[dict(time_s=1)]
        self.assertEqual(run.evaluate_selected(np.array([1.,1.5]),seg,r)['boundary_observed'],0)
        self.assertEqual(run.evaluate_selected(np.array([.5,1.]),seg,r)['boundary_observed'],1)
    def test_stage_interval_is_half_open(self):
        seg=[dict(start_s=1,end_s=2,label='Adding oil',category='addition_labelled_stage')]
        self.assertEqual(run.evaluate_selected(np.array([2.]),seg,[])['addition_stage_hit'],0)
if __name__=='__main__':unittest.main()
