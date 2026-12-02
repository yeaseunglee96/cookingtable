"""Independent scalar bin means, exhaustive distances and leakage invariants."""
import math
import unittest
import numpy as np
from occupancy_motifs import temporal_motifs, exemplar_indices, reference_videos, distance_ratio, VIEWS


def scalar_motif(x, i, h, channels, order):
    rows = [[math.fsum(float(x[t, c]) for t in range(i+(j-2)*h, i+(j-1)*h))/h
             for c in channels] for j in range(4)]
    average = [math.fsum(rows[j][c] for j in range(4))/4 for c in range(len(channels))]
    centered = [[rows[j][c]-average[c] for c in range(len(channels))] for j in range(4)]
    if order == 'unordered':
        centered = np.sort(np.array(centered), axis=0).tolist()
    flat = [v for row in centered for v in row]
    divisor = max(math.sqrt(math.fsum(v*v for v in flat)), .005*math.sqrt(len(flat)))
    return np.array([v/divisor for v in flat])


class MotifTests(unittest.TestCase):
    def test_random_scalar_contexts(self):
        rng = np.random.default_rng(5201)
        for n in [7, 17, 43, 129]:
            x = rng.random((n, 12))
            for w in [1, 2, 4]:
                for view, channels in VIEWS.items():
                    for order in ['signed', 'unordered']:
                        r = temporal_motifs(x, 4, w, view, order)
                        for i in range(n):
                            expected = scalar_motif(x, i, int(2*w), channels, order) if r['valid'][i] else np.zeros(len(channels)*4)
                            np.testing.assert_allclose(r['descriptors'][i], expected, atol=2e-12, rtol=0)
                        np.testing.assert_array_equal(r['times'], (np.arange(n)-.5)/4)

    def test_direction_and_unordered_control(self):
        x = np.zeros((40, 12));x[20:] = .8
        y = x[::-1].copy()
        a = temporal_motifs(x, 4, 2, 'mixed')['descriptors'][20]
        b = temporal_motifs(y, 4, 2, 'mixed')['descriptors'][20]
        np.testing.assert_allclose(a, -b, atol=1e-12, rtol=0)
        self.assertGreater(np.linalg.norm(a-b), 1.99)
        a = temporal_motifs(x, 4, 2, 'mixed', 'unordered')['descriptors'][20]
        b = temporal_motifs(y, 4, 2, 'mixed', 'unordered')['descriptors'][20]
        np.testing.assert_allclose(a, b, atol=1e-12, rtol=0)

    def test_static_offsets_and_amplitude(self):
        rng = np.random.default_rng(12);x = rng.random((120, 12))*.1
        a = temporal_motifs(x, 4, 2, 'color')
        b = temporal_motifs(x+.3, 4, 2, 'color')
        np.testing.assert_allclose(a['descriptors'], b['descriptors'], atol=2e-12, rtol=0)
        r = temporal_motifs(np.full((10000, 12), .27), 4, 4, 'mixed')
        self.assertLess(abs(r['descriptors']).max(), 1e-9)
        tiny = temporal_motifs(x*1e-4, 4, 2, 'color')['descriptors']
        self.assertLess(np.linalg.norm(tiny, axis=1).max(), .01)

    def test_exemplars_and_group_exclusion(self):
        r = temporal_motifs(np.zeros((120, 12)), 4, 2, 'mixed')
        positive, negative = exemplar_indices(r['times'], r['valid'], [6., 13.])
        self.assertTrue(r['valid'][positive].all() and r['valid'][negative].all())
        self.assertTrue((abs(r['times'][negative, None]-np.array([6., 13.])).min(axis=1) > 2).all())
        # A nearer invalid positive is dropped, never moved to a valid context.
        p, _ = exemplar_indices(r['times'], r['valid'], [.1, 13.])
        self.assertEqual(len(p), 1)
        items = [dict(id='a', source_group='g'), dict(id='b', source_group='g'),
                 dict(id='c', source_group='h'), dict(id='d', source_group='j')]
        folds = dict(a=0, b=1, c=0, d=1)
        self.assertEqual(reference_videos(items, folds, 0, 'a'), ['d'])
        self.assertEqual(reference_videos(items, folds, 1, 'c'), ['a'])

    def test_exhaustive_scalar_distances(self):
        rng = np.random.default_rng(52)
        for size in [1, 2, 7]:
            q = rng.normal(size=(13, 12));p = rng.normal(size=(size, 12));n = rng.normal(size=(size+1, 12))
            for k in [1, 3, 20]:
                r = distance_ratio(q, p, n, k)
                expected = []
                for row in q:
                    d = []
                    for bank in [p, n]:
                        ds = sorted(math.fsum(float(a-b)**2 for a, b in zip(row, x)) for x in bank)
                        d.append(math.fsum(ds[:k])/min(k, len(ds)))
                    expected.append(d[1]/sum(d))
                np.testing.assert_allclose(r['scores'], expected, atol=2e-12, rtol=0)
        r = distance_ratio(np.zeros((8, 3)), np.zeros((1, 3)), np.zeros((1, 3)))
        np.testing.assert_array_equal(r['scores'], np.full(8, .5))
        self.assertTrue(r['neutral'].all())


if __name__ == '__main__':
    unittest.main()
