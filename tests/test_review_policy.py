import copy
import importlib.util
import json
from pathlib import Path
import random
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('research_guard', ROOT / 'tools/review_policy/guard.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
CONFIG = json.loads((ROOT / '.gitlab/review_policy.json').read_text(encoding='utf-8'))


class FakeAPI:
    def __init__(self, mr, notes):
        self.mr, self.notes, self.calls = mr, notes, []
        self.server_time = '2026-10-16T09:00:00+00:00'

    def call(self, path, method='GET', body=None):
        self.calls.append((path, method, body))
        if path == '/user':
            return {'id': 99}
        if method == 'PUT':
            self.mr['reviewers'] = [{'id': i} for i in body['reviewer_ids']]
        return copy.deepcopy(self.mr)

    def pages(self, path):
        if path.endswith('/members/all'):
            return [{'username': name, 'id': i + 1, 'access_level': 30} for i, name in enumerate(CONFIG['team'])]
        if path.endswith('/notes'):
            return copy.deepcopy(self.notes)
        return []


class ReviewPolicyTests(unittest.TestCase):
    def test_scope_includes_deleted_or_old_rename_paths_and_excludes_labels(self):
        self.assertTrue(guard.requires_review(['research/papers/old/review.md'], CONFIG['review_paths']))
        self.assertTrue(guard.requires_review(['methods/new.py'], CONFIG['review_paths']))
        self.assertFalse(guard.requires_review(['video/0. A/labels_A.csv'], CONFIG['review_paths']))
        self.assertFalse(guard.requires_review(['methods-copy/readme.md'], CONFIG['review_paths']))

    def test_balanced_selection_excludes_author_and_higher_workload(self):
        team = ['a', 'b', 'c', 'd']
        assignments = {'1': {'reviewer': 'b'}, '2': {'reviewer': 'c'}}
        for seed in range(20):
            self.assertEqual(guard.choose_reviewer(team, 'a', assignments, random.Random(seed)), 'd')

    def test_operating_indexes_excluded_but_real_research_and_mixed_changes_require_review(self):
        prefixes, excluded = CONFIG['review_paths'], CONFIG['review_excluded_paths']
        for path in excluded:
            self.assertFalse(guard.requires_review([path], prefixes, excluded))
        self.assertTrue(guard.requires_review(['research/papers/paper-a/README.md'], prefixes, excluded))
        self.assertTrue(guard.requires_review(['research/papers/README.md', 'research/papers/paper-a/review.md'], prefixes, excluded))

    def test_no_other_reviewer_fails(self):
        with self.assertRaises(ValueError):
            guard.choose_reviewer(['a'], 'a', {})

    def note(self, text='[지식공유] 핵심을 읽고 적용할 부분을 정리했습니다.', author=2, time='2026-10-16T09:00:03Z'):
        return {'id': 7, 'body': text, 'author': {'id': author}, 'created_at': time, 'system': False}

    def valid(self, note):
        return guard.valid_note(note, 2, '2026-10-16T09:00:01Z', '[지식공유]', 60)

    def test_comment_boundary_counts_prefix_spaces_and_korean(self):
        self.assertTrue(self.valid(self.note('[지식공유]' + '가' * 54)))
        self.assertFalse(self.valid(self.note('[지식공유]' + '가' * 55)))
        self.assertFalse(self.valid(self.note('[지식공유]   ')))

    def test_rejects_wrong_author_system_missing_prefix_and_stale_comment(self):
        self.assertFalse(self.valid(self.note(author=1)))
        self.assertFalse(self.valid(dict(self.note(), system=True)))
        self.assertFalse(self.valid(self.note('확인했습니다.')))
        self.assertFalse(self.valid(self.note(time='2026-10-16T08:59:59Z')))

    def test_persisted_assignment_and_new_revision_require_new_comment(self):
        mr = {'iid': 12, 'sha': 'a' * 40, 'diff_refs': {'base_sha': 'b' * 40, 'head_sha': 'a' * 40},
              'source_project_id': CONFIG['project_id'], 'source_branch': 'research/test',
              'author': {'username': CONFIG['team'][0]}, 'reviewers': [], 'web_url': 'https://lab.ssafy.com/example'}
        with tempfile.TemporaryDirectory() as temp:
            api = FakeAPI(mr, [])
            first = guard.Gate(CONFIG, api, temp)
            first.changed_paths = lambda _: ['research/papers/test/review.md']
            first.process(copy.deepcopy(mr))
            state = json.loads((Path(temp) / 'assignments.json').read_text(encoding='utf-8'))['12']
            self.assertNotEqual(state['reviewer'], mr['author']['username'])
            self.assertEqual(api.calls[-1][2]['state'], 'pending')
            api.notes = [self.note(author=state['reviewer_id'])]
            resumed = guard.Gate(CONFIG, api, temp)
            resumed.process(copy.deepcopy(mr))
            self.assertEqual(api.calls[-1][2]['state'], 'success')
            self.assertEqual(resumed.state['12']['reviewer'], state['reviewer'])
            mr['sha'] = mr['diff_refs']['head_sha'] = 'c' * 40
            api.server_time = '2026-10-16T10:00:00+00:00'
            resumed.changed_paths = lambda _: ['research/papers/test/review.md']
            resumed.process(copy.deepcopy(mr))
            self.assertEqual(api.calls[-1][2]['state'], 'pending')
            self.assertEqual(resumed.state['12']['reviewer'], state['reviewer'])

    def test_nonresearch_change_passes_without_assignment(self):
        mr = {'iid': 1, 'sha': 'a' * 40, 'diff_refs': {'base_sha': 'b' * 40}, 'source_branch': 'labels', 'web_url': 'https://lab.ssafy.com/example'}
        with tempfile.TemporaryDirectory() as temp:
            api = FakeAPI(mr, [])
            gate = guard.Gate(CONFIG, api, temp)
            gate.changed_paths = lambda _: ['video/test/labels_A.csv']
            gate.process(mr)
            self.assertEqual(api.calls[-1][2]['state'], 'success')
            self.assertNotIn('reviewer', gate.state['1'])

    def test_scope_policy_change_releases_previous_bot_assignment_and_workload(self):
        mr = {'iid': 19, 'sha': 'a' * 40, 'diff_refs': {'base_sha': 'b' * 40, 'head_sha': 'a' * 40},
              'source_project_id': CONFIG['project_id'], 'source_branch': 'docs/guide',
              'author': {'username': CONFIG['team'][0]}, 'reviewers': [], 'web_url': 'https://lab.ssafy.com/example'}
        old_config = copy.deepcopy(CONFIG)
        old_config.pop('review_excluded_paths')
        with tempfile.TemporaryDirectory() as temp:
            api = FakeAPI(mr, [])
            first = guard.Gate(old_config, api, temp)
            first.changed_paths = lambda _: ['research/papers/README.md']
            first.process(copy.deepcopy(mr))
            self.assertIn('reviewer', first.state['19'])
            resumed = guard.Gate(CONFIG, api, temp)
            resumed.changed_paths = first.changed_paths
            resumed.process(copy.deepcopy(api.mr))
            self.assertFalse(resumed.state['19']['required'])
            self.assertNotIn('reviewer', resumed.state['19'])
            self.assertNotIn('reviewer_id', resumed.state['19'])
            self.assertEqual(api.mr['reviewers'], [])
            self.assertEqual(api.calls[-1][2]['state'], 'success')

    def test_push_during_check_cannot_pass(self):
        mr = {'iid': 1, 'sha': 'a' * 40, 'diff_refs': {'base_sha': 'b' * 40}, 'source_branch': 'labels', 'web_url': 'https://lab.ssafy.com/example'}
        current = copy.deepcopy(mr)
        current['sha'] = 'c' * 40
        with tempfile.TemporaryDirectory() as temp:
            api = FakeAPI(current, [])
            gate = guard.Gate(CONFIG, api, temp)
            gate.changed_paths = lambda _: ['video/test/labels_A.csv']
            with self.assertRaises(RuntimeError):
                gate.process(mr)
            self.assertFalse(any(call[2] and call[2].get('state') == 'success' for call in api.calls))

    def test_unchanged_bot_status_does_not_create_duplicate_jobs(self):
        mr = {'iid': 1, 'sha': 'a' * 40, 'source_branch': 'labels', 'web_url': 'https://lab.ssafy.com/example'}
        existing = {'name': 'research-review/MR-1', 'ref': 'labels', 'status': 'pending',
                    'description': 'Waiting for review', 'allow_failure': False, 'author': {'id': 99}}
        with tempfile.TemporaryDirectory() as temp:
            api = FakeAPI(mr, [])
            api.pages = lambda _: [existing]
            gate = guard.Gate(CONFIG, api, temp)
            gate.status(mr, 'pending', 'Waiting for review')
            self.assertFalse(any(call[1] == 'POST' for call in api.calls))
            gate.status(mr, 'pending', 'Still waiting, with a different description')
            self.assertFalse(any(call[1] == 'POST' for call in api.calls))
            existing['author']['id'] = 100
            gate.status(mr, 'pending', 'Waiting for review')
            self.assertTrue(any(call[1] == 'POST' for call in api.calls))


if __name__ == '__main__':
    unittest.main()
