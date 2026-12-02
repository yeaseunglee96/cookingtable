"""Offline contract tests; synthesize images locally and never contact a model."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from validate import SCHEMA_VALIDATOR, validate_response


class TeacherContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.frames = []
        for second in range(4):
            path = self.root / f'{second}.png'
            Image.new('RGB', (1280, 720), (second, 10, 20)).save(path)
            self.frames.append({'time_s': 10 + second, 'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                'width': 1280, 'height': 720})
        self.job = {'job_id': 'job-a', 'video_id': 'sha256-a', 'oid': 'sha256:a'*32, 'source_group': 'group-a',
                    'split': 'train', 'window_start_s': 10, 'window_end_s': 14, 'sample_fps': 1,
                    'frame_height': 720, 'requested_model': 'gpt-6-luna', 'frames': self.frames,
                    'prompt_version': 'luna_teacher_720p1fps_v1'}
        self.response = {'schema_version': 1, 'job_id': 'job-a', 'requested_model': 'gpt-6-luna',
                         'actual_model': None, 'actual_model_source': 'unknown',
                         'segments': [{'start_s': 10, 'end_s': 12, 'description': 'Pan stays visible; no clear action.', 'reviewed': False},
                                      {'start_s': 12, 'end_s': 14, 'description': 'A hand stirs ingredients in the pan.', 'reviewed': False}],
                         'boundaries': [{'time_s': 12, 'kind': 'cooking_event', 'confidence': .8, 'uncertain': False}],
                         'quality_notes': [], 'created_utc': '2026-10-20T07:00:00Z'}

    def tearDown(self):
        self.temp.cleanup()

    def assertInvalid(self, job=None, response=None, phrase=None):
        errors = validate_response(job or self.job, response or self.response)
        self.assertTrue(errors)
        if phrase:
            self.assertTrue(any(phrase in e for e in errors), errors)

    def test_valid_unknown_model_and_unknown_confidence(self):
        response = json.loads(json.dumps(self.response))
        response['boundaries'][0]['confidence'] = None
        self.assertTrue(SCHEMA_VALIDATOR.is_valid(response))
        self.assertEqual([], validate_response(self.job, response))

    def test_context_frames_are_allowed_but_labels_stay_in_core_window(self):
        job = json.loads(json.dumps(self.job))
        job['context_start_s'], job['context_end_s'] = 8, 16
        for second in [8, 9, 14, 15]:
            path = self.root / f'{second}.png'
            Image.new('RGB', (1280, 720), (second, 10, 20)).save(path)
            job['frames'].append({'time_s': second, 'path': str(path),
                                  'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                  'width': 1280, 'height': 720})
        job['frames'].sort(key=lambda frame: frame['time_s'])
        self.assertEqual([], validate_response(job, self.response))

    def test_full_window_partition_is_required(self):
        response = json.loads(json.dumps(self.response))
        response['segments'][1]['start_s'] = 12.25
        self.assertInvalid(response=response, phrase='gap or overlaps')

    def test_human_review_flag_cannot_be_promoted(self):
        response = json.loads(json.dumps(self.response))
        response['segments'][0]['reviewed'] = True
        self.assertInvalid(response=response, phrase='False was expected')

    def test_boundary_must_be_internal_and_sample_aligned(self):
        response = json.loads(json.dumps(self.response))
        response['boundaries'][0]['time_s'] = 12.5
        self.assertInvalid(response=response, phrase='aligned')
        response['boundaries'][0]['time_s'] = 14
        self.assertInvalid(response=response, phrase='internal')

    def test_actual_model_unknown_cannot_be_inferred(self):
        response = json.loads(json.dumps(self.response))
        response['actual_model'] = 'gpt-6-luna'
        self.assertInvalid(response=response, phrase='actual_model=null')

    def test_image_digest_and_dimensions_are_verified(self):
        job = json.loads(json.dumps(self.job))
        job['frames'][0]['sha256'] = '0' * 64
        self.assertInvalid(job=job, phrase='sha256 mismatch')
        bad_path = self.root / 'bad.png'
        Image.new('RGB', (1279, 720)).save(bad_path)
        job = json.loads(json.dumps(self.job))
        job['frames'][0].update(path=str(bad_path), sha256=hashlib.sha256(bad_path.read_bytes()).hexdigest())
        self.assertInvalid(job=job, phrase='image is 1279x720')

    def test_duplicate_frame_times_are_rejected(self):
        job = json.loads(json.dumps(self.job))
        job['frames'][1]['time_s'] = job['frames'][0]['time_s']
        self.assertInvalid(job=job, phrase='strictly increasing')


if __name__ == '__main__':
    unittest.main()
