import json
from pathlib import Path
import unittest
from gates import temporal_support, copied_prefix_at_cap, next_route

HERE=Path(__file__).resolve().parent


class GateTests(unittest.TestCase):
    def test_example_times_cannot_override_real_evidence_times(self):
        self.assertFalse(temporal_support(1,3,[960,963],1407))
        self.assertTrue(temporal_support(961,963,[960,963],1407))

    def test_s4_failure_must_not_spend_more_s3_frames(self):
        self.assertEqual(next_route(True,True,False,True,True),'S4_regroup_or_train')

    def test_prefix_copy_is_detected_without_rejecting_every_long_stage(self):
        self.assertTrue(copied_prefix_at_cap(['a','b'],['a','b','c'],2))
        self.assertFalse(copied_prefix_at_cap(['a','c'],['a','b','c'],2))

    def test_only_train_targets_exist_and_no_teacher_is_forged_as_student(self):
        manifest=json.loads((HERE/'manifest.json').read_text());allowed=set(manifest['train_clips'])
        files=list((HERE/'targets/train').glob('*.json'));self.assertEqual(len(files),36)
        for p in files:
            d=json.loads(p.read_text());self.assertIn(d['clip'],allowed)
            self.assertFalse(d['student_s3_input_ready']);self.assertFalse(d['training_allowed_now'])
        self.assertFalse((HERE/'targets/final').exists())


if __name__=='__main__':unittest.main()
