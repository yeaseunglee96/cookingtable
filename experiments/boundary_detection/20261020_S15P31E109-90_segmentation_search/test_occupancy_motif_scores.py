import unittest
import numpy as np
from occupancy_motif_scores import interpolate_supported, mix_supported, OccupancyMotifScores


class ScoreAdapterTests(unittest.TestCase):
    def test_support_and_baseline_edges(self):
        times = (np.arange(12)-.5)/4
        valid = np.zeros(12, bool);valid[3:9] = True
        scores = np.linspace(0, 1, 12)
        anchors = np.array([-2, times[2], times[3], (times[4]+times[5])/2, times[8], times[9], 10])
        cue, supported = interpolate_supported(times, scores, valid, anchors)
        np.testing.assert_array_equal(supported, [False, False, True, True, True, False, False])
        np.testing.assert_allclose(cue, [0, 0, scores[3], (scores[4]+scores[5])/2, scores[8], 0, 0], atol=1e-12, rtol=0)
        base = np.full(len(anchors), .8)
        mixed = mix_supported(base, cue, supported, .5)
        np.testing.assert_array_equal(mixed[~supported], base[~supported])
        np.testing.assert_allclose(mixed[supported], (base[supported]+cue[supported])/2)
        np.testing.assert_array_equal(mix_supported(None, cue, supported, 1), cue)
        bad = valid.copy();bad[5] = False
        with self.assertRaises(AssertionError):interpolate_supported(times, scores, bad, anchors)

    def test_templates_only_read_allowed_references(self):
        obj = OccupancyMotifScores.__new__(OccupancyMotifScores)
        obj.references = {(0, 'query'): ['ref']}
        # No query/excluded-fold bank or feature exists: accessing it must fail.
        obj.banks = {('ref', 2):dict(positive_indices=[1], background_indices=[0, 2])}
        obj.data = {('ref', 'mixed', 'signed', 2):dict(descriptors=np.array([[0, 1], [2, 3], [4, 5.]]))}
        p, n = obj.templates(0, 'query', 'mixed', 'signed', 2)
        np.testing.assert_array_equal(p, [[2, 3]])
        np.testing.assert_array_equal(n, [[0, 1], [4, 5]])


if __name__ == '__main__':
    unittest.main()
