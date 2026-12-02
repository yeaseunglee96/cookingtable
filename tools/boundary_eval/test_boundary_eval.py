"""Regression: the shared evaluator must reproduce saved historical results exactly.

Fixtures are existing committed run outputs; nothing here is refit or re-inferred.
"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boundary_eval as be  # noqa: E402

E = be.ROOT / 'experiments/boundary_detection'
FROZEN_V3 = E / '20261026_S15P31E109-193_human_dev/runs/frozen_v3/results.json'
DEV107 = E / '20261027_S15P31E109-193_ai100_provenance/runs/dev107-fixed-v1/result.json'
CONTEXT_DRAFT = E / '20261027_S15P31E109-193_agy_context_1fps/runs/agy-1fps-001/contextual-label-draft.json'
DEV107_ID = 'sha256-dccab305e722'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class ReferenceLoading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = be.load_references()

    def test_all_sixteen_pass_reviewed_checks(self):
        self.assertEqual(self.refs['excluded'], {})
        self.assertEqual(len(self.refs['videos']), 16)

    def test_references_match_frozen_v3(self):
        saved = read(FROZEN_V3)['baseline']['per_clip']
        self.assertEqual(len(saved), 16)
        for clip in saved:
            self.assertEqual(self.refs['videos'][clip['id']]['references_s'], clip['references_s'], clip['id'])
        self.assertEqual(sum(len(v['references_s']) for v in self.refs['videos'].values()), 286)

    def test_unreviewed_segment_is_excluded_not_kept(self):
        row = next(r for r in _manifest_rows() if r['video_id'] == DEV107_ID)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for field in ('annotation_path', 'review_path', 'audit_path'):
                (root / row[field]).parent.mkdir(parents=True, exist_ok=True)
                (root / row[field]).write_bytes((be.ROOT / row[field]).read_bytes())
            review = read(root / row['review_path'])
            oid = row['oid'].removeprefix('sha256:')
            next(v for v in review['videos'] if v['sha256'] == oid)['annotation']['segments'][3]['reviewed'] = False
            raw = json.dumps(review, ensure_ascii=False).encode()
            (root / row['review_path']).write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'reviewed:true'):
                be.reviewed_reference(dict(row, review_sha256=be.sha_bytes(raw)), root)
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                be.reviewed_reference(row, root)


class MetricReproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = be.load_references()

    def test_frozen_v3_per_clip_and_micro(self):
        saved = read(FROZEN_V3)
        for method in ('baseline', 'mobile'):
            preds = {c['id']: {'boundaries_s': c['predictions_s']} for c in saved[method]['per_clip']}
            out = be.evaluate(preds, self.refs)
            self.assertEqual(out['coverage']['missing_prediction'], [])
            for t in ('1', '3', '5'):
                for k, v in saved[method]['micro'][t].items():
                    self.assertAlmostEqual(out['micro'][t][k], v, places=12, msg=f'{method} {t} {k}')
            got = {c['video_id']: c for c in out['per_clip']}
            for clip in saved[method]['per_clip']:
                self.assertEqual(got[clip['id']]['metrics']['3'], clip['metrics']['3'])
            self.assertEqual(out['short_reference_count_3'], saved[method]['short_reference_count'])
            self.assertEqual(out['short_missed_3'], saved[method]['short_missed'])

    def test_dev107_four_methods(self):
        saved = read(DEV107)
        self.assertEqual(self.refs['videos'][DEV107_ID]['references_s'], saved['references_s'])
        for run in saved['runs']:
            out = be.evaluate({DEV107_ID: {'boundaries_s': run['predictions_s']}}, self.refs)
            for t in ('1', '3', '5'):
                for k in ('tp', 'fp', 'fn', 'precision', 'recall', 'f1'):
                    self.assertAlmostEqual(out['micro'][t][k], run['metrics'][t][k], places=12, msg=f"{run['method']} {t} {k}")
        f1 = {r['method']: round(r['metrics']['3']['f1'], 4) for r in saved['runs']}
        self.assertEqual(f1['contextual_exact_label_grid'], 0.8485)

    def test_dev107_from_saved_label_segments(self):
        # The saved unreviewed AI draft is a prediction input here, never a reference.
        draft = read(CONTEXT_DRAFT)
        out = be.evaluate({DEV107_ID: {'segments': draft['segments']}}, self.refs)
        self.assertAlmostEqual(out['micro']['3']['f1'], 28 / 33, places=12)


class SegmentsAndComparison(unittest.TestCase):
    def test_label_grid_to_boundaries(self):
        grid = [{'start_s': float(i), 'end_s': float(i + 1), 'label': lab}
                for i, lab in enumerate(['a', 'a', 'b', 'b', 'b', 'a', 'c'])]
        self.assertEqual(be.boundaries_from_segments(grid), [2.0, 5.0, 6.0])

    def test_missing_prediction_is_not_zero(self):
        refs = be.load_references()
        out = be.evaluate({DEV107_ID: {'boundaries_s': [5.0]}}, refs)
        self.assertEqual(out['coverage']['evaluated'], [DEV107_ID])
        self.assertEqual(len(out['coverage']['missing_prediction']), 15)
        self.assertEqual(out['micro']['3']['fn'], 18)

    def test_compare_blocks_on_condition_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'p.json'
            p.write_text(json.dumps({'schema_version': be.SCHEMA_PREDICTIONS, 'method': 'x',
                                     'predictions': {DEV107_ID: {'boundaries_s': [5.0, 20.0]}}}), encoding='utf-8')
            a = be.run_evaluation(p)
            b = be.run_evaluation(p, tolerances=(3.0,))
            self.assertTrue(be.compare(a, a)['comparable'])
            self.assertEqual(be.compare(a, a)['right_minus_left'], 0)
            blocked = be.compare(a, b)
            self.assertFalse(blocked['comparable'])
            self.assertIn('different:tolerances_s', blocked['blocked_reasons'])

    def test_write_new_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'r.json'
            be.write_new(path, {})
            with self.assertRaises(FileExistsError):
                be.write_new(path, {})


def _manifest_rows():
    import csv
    with (be.ROOT / 'Dataset/manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


if __name__ == '__main__':
    unittest.main()
