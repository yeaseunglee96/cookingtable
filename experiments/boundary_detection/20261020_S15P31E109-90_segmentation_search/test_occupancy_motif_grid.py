import json
import unittest
from search import HERE
from occupancy_motif_model import configurations, condition


class MotifGridTests(unittest.TestCase):
    def test_budget_and_pure_cue_not_duplicated(self):
        cfg = json.loads((HERE/'config_occupancy_motif.json').read_text(encoding='utf-8'))
        values = configurations(cfg)
        self.assertEqual(len(values)*32, 66112)
        self.assertEqual(len(values)*128, 264448)
        self.assertEqual(len({condition(s) for s in values.values()}), 8)
        pure = [s for s in values.values() if s['family'] == 'occupancy_motif' and s['base_objective'] is None]
        self.assertEqual(len(pure), 6*2*24)
        self.assertTrue(all(s['motif_weight'] == 1 for s in pure))
        # Full frozen controls have no new operating-point fields to override them.
        frozen = [s for s in values.values() if s['family'] == 'frozen_joint75']
        self.assertEqual(len(frozen), 2)
        self.assertTrue(all(set(s) == {'family', 'base_objective'} for s in frozen))


if __name__ == '__main__':
    unittest.main()
