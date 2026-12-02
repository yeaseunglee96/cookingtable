import itertools
import unittest
import numpy as np
from video_reference_retrieval import video_signature, rank_groups, choose_references


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.groups = dict(q='query', a='A', b='B', c='A', d='C')
        self.signatures = {
            'clip': dict(q=np.array([1., 0]), a=np.array([1., 0]),
                         b=np.array([0., 1]), c=np.array([0., 1]), d=np.array([-1., 0])),
            'dino_mean': dict(q=np.array([0., 1]), a=np.array([1., 0]),
                              b=np.array([0., 1]), c=np.array([0., 1]), d=np.array([0., -1]))}

    def test_equal_frame_mean_and_permutation(self):
        x = np.array([[2., 0], [0., 7], [0., 3]])
        expected = np.array([1., 2])/np.sqrt(5)
        np.testing.assert_allclose(video_signature(x), expected, atol=1e-15)
        np.testing.assert_allclose(video_signature(x[[2, 0, 1]]), expected, atol=1e-15)

    def test_group_centroid_and_scalar_cosine(self):
        rows = rank_groups('q', ['d', 'a', 'c', 'b'], self.groups, self.signatures, {'clip': 1.})
        self.assertEqual([r['source_group'] for r in rows], ['A', 'B', 'C'])
        self.assertEqual(rows[0]['reference_videos'], ['a', 'c'])
        self.assertAlmostEqual(rows[0]['similarity'], 1/np.sqrt(2), places=15)
        self.assertEqual(rows[1]['similarity'], 0.)
        self.assertEqual(rows[2]['similarity'], -1.)

    def test_multimodal_group_choice_and_order_invariance(self):
        expected = choose_references('q', ['a', 'b', 'c', 'd'], self.groups, self.signatures, 'mix1')
        # A cosine=.707 per modality;B cosine=(0+1)/2=.5.
        self.assertEqual(expected['reference_videos'], ['a', 'c'])
        for refs in itertools.permutations(['a', 'b', 'c', 'd']):
            self.assertEqual(choose_references('q', refs, self.groups, self.signatures, 'mix1'), expected)

    def test_tie_breaks_by_group_not_input_order(self):
        for ref in ['a', 'b', 'c']:
            self.signatures['clip'][ref] = np.array([1., 0.])
        rows = rank_groups('q', ['b', 'c', 'a'], self.groups, self.signatures, {'clip': 1.})
        self.assertEqual([r['source_group'] for r in rows], ['A', 'B'])
        self.assertEqual(rows[0]['similarity'], rows[1]['similarity'])

    def test_different_modal_dimensions_and_small_pool(self):
        self.signatures['dino_mean'] = {k: np.r_[v, 0.] for k, v in self.signatures['dino_mean'].items()}
        row = choose_references('q', ['a', 'b'], self.groups, self.signatures, 'mix7')
        self.assertTrue(row['fewer_groups_than_requested'])
        self.assertEqual(row['available_groups'], 2)
        self.assertEqual(set(row['reference_videos']), {'a', 'b'})

    def test_reject_invalid_or_leaking_inputs(self):
        for x in [np.zeros((1, 2)), np.array([[np.nan, 1.]]), np.zeros((0, 2))]:
            with self.assertRaises(AssertionError):
                video_signature(x)
        for refs in [[], ['a', 'a'], ['q']]:
            with self.assertRaises(AssertionError):
                rank_groups('q', refs, self.groups, self.signatures, {'clip': 1.})
        groups = dict(self.groups, a='query')
        with self.assertRaises(AssertionError):
            rank_groups('q', ['a'], groups, self.signatures, {'clip': 1.})


if __name__ == '__main__':
    unittest.main()
