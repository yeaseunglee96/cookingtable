"""Unit tests for the scoring and parsing pieces that every reported number depends on.

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import itertools
import random
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from s1bench.evaluate import match  # noqa: E402
from s1bench.methods import budget_counts, kts_boundaries, ranked_peaks  # noqa: E402
from compare_xlsx_answers import parse_range  # noqa: E402


def brute_force(gt, pred, tol):
    """Best (count, -error) over all one-to-one monotone pairings, by exhaustive search."""
    best = (0, 0.0)
    for k in range(1, min(len(gt), len(pred)) + 1):
        for gs in itertools.combinations(range(len(gt)), k):
            for ps in itertools.combinations(range(len(pred)), k):
                errs = [abs(gt[g] - pred[p]) for g, p in zip(gs, ps)]
                if max(errs) <= tol:
                    best = max(best, (k, -sum(errs)))
    return best


class MatchTest(unittest.TestCase):
    def test_matches_exhaustive_optimum(self):
        rng = random.Random(7)
        for _ in range(300):
            gt = sorted(round(rng.uniform(0, 30), 1) for _ in range(rng.randint(0, 5)))
            pred = sorted(round(rng.uniform(0, 30), 1) for _ in range(rng.randint(0, 5)))
            tol = rng.choice([0.5, 1.0, 3.0, 5.0])
            m = match(gt, pred, tol)
            count, neg_err = brute_force(gt, pred, tol)
            self.assertEqual(m["found"], count, (gt, pred, tol))
            if count:
                self.assertAlmostEqual(sum(x["error_s"] for x in m["matches"]), -neg_err, places=3)

    def test_one_to_one_and_inclusive_tolerance(self):
        m = match([10.0], [5.0, 15.0, 10.5], 5.0)
        self.assertEqual(m["found"], 1)
        self.assertEqual(m["matches"][0]["candidate_s"], 10.5)
        self.assertEqual(match([10.0], [15.0], 5.0)["found"], 1)
        self.assertEqual(match([10.0], [15.01], 5.0)["found"], 0)

    def test_empty_inputs(self):
        self.assertEqual(match([], [1.0], 5.0)["found"], 0)
        self.assertEqual(match([1.0], [], 5.0)["found"], 0)


class MethodHelpersTest(unittest.TestCase):
    def test_budget_counts(self):
        self.assertEqual(budget_counts(300), {"2": 10, "4": 20, "8": 40})

    def test_kts_finds_planted_cuts(self):
        rng = np.random.default_rng(0)
        centers = rng.normal(size=(4, 16))
        x = np.concatenate([np.repeat(c[None], n, 0) for c, n in zip(centers, (10, 7, 12, 9))])
        x = x + 0.01 * rng.normal(size=x.shape)
        x /= np.linalg.norm(x, axis=1, keepdims=True)
        self.assertEqual(kts_boundaries(x, 3), [10.0, 17.0, 29.0])

    def test_ranked_peaks_respects_gap(self):
        t = np.arange(20, dtype=float)
        s = np.zeros(20)
        s[[5, 6, 12]] = [3, 2.9, 1]
        sel = ranked_peaks(t, s, gap=3)
        self.assertEqual(sel[:2], [5, 12])


class SpreadsheetTimeTest(unittest.TestCase):
    def test_korean_ranges(self):
        cases = {
            "00초": (0, None), "02초~5초": (2, 5), "09~11초": (9, 11), "56~1분 5초": (56, 65),
            "1분 7~12": (67, 72), "2분 15초~25초": (135, 145), "3분3초~38초": (183, 218),
            "1분  54초~ 2분": (114, 120), "6분 6 초": (366, None), "0초~ 초": (0, None),
            "3분~3분 3초": (180, 183),
        }
        for text, want in cases.items():
            self.assertEqual(parse_range(text), want, text)


class PeltBudgetTest(unittest.TestCase):
    def test_penalty_search_hits_budget(self):
        try:
            from s1bench.ptt import l2_costs, pelt_budget
            l2_costs(np.eye(3))
        except Exception as exc:  # the kit is optional outside Robotable
            self.skipTest(f"portable-transition-tests unavailable: {exc}")
        rng = np.random.default_rng(1)
        centers = rng.normal(size=(5, 8))
        x = np.concatenate([np.repeat(c[None], 12, 0) for c in centers]) + 0.05 * rng.normal(size=(60, 8))
        cuts, beta = pelt_budget(l2_costs(x), 2, 4)
        self.assertEqual(cuts, [12, 24, 36, 48])
        self.assertGreater(beta, 0)


if __name__ == "__main__":
    unittest.main()
