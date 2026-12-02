"""Synthetic contract tests; no real final-test labels or provider calls."""
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import (TemporalBoundaryModel, eligible_boundaries, fit_normalization,
                   interval_mask, load_features, mode_mask, restore_checkpoint, soft_targets, tensor_inputs)
from evaluate import (baseline_raw, match_boundaries, peaks, score_split, select_threshold)
from train import fit_one, predict_ensemble, loss_sampling_pool


def synthetic(split="train"):
    meta = {"id": "synthetic", "original_sha256": "synth-original", "source_identity": "synth-source",
            "source_group": "synthetic-group", "split": split, "duration_s": 16., "feature_path": "sample.npz",
            "boundary_times_s": [3.25, 8.5, 14.], "unknown_intervals_closed_s": [[7., 9.]],
            "segments": [{"start_s": 0., "end_s": 3.25, "label": "a", "reviewed": False},
                         {"start_s": 3.25, "end_s": 8.5, "label": "b", "reviewed": False},
                         {"start_s": 8.5, "end_s": 14., "label": "c", "reviewed": False},
                         {"start_s": 14., "end_s": 16., "label": "d", "reviewed": False}]}
    t = np.arange(16, dtype=np.float64) + .1
    rng = np.random.default_rng(17)
    arrays = {"timestamps_s": t, "support_intervals_s": np.column_stack([np.maximum(0, t - 1), t]),
              "embedding": rng.normal(size=(16, 8)).astype(np.float32),
              "difference": rng.normal(size=(16, 9)).astype(np.float32),
              "embedding_valid": np.ones(16, bool), "difference_valid": np.array([False] + [True] * 15)}
    arrays["supervision_valid"] = interval_mask(arrays["support_intervals_s"], meta)
    arrays["targets"] = soft_targets(t, eligible_boundaries(meta))
    return meta, arrays


class MaskAndNormalizationTests(unittest.TestCase):
    def test_fully_masked_clips_excluded_only_from_shared_sgd_pool(self):
        m, a = synthetic()
        empty_meta, empty_arrays = synthetic()
        empty_meta = {**empty_meta, "id": "empty"}
        empty_arrays["supervision_valid"][:] = False
        pool, receipt = loss_sampling_pool([(m, a), (empty_meta, empty_arrays)])
        self.assertEqual([meta["id"] for meta, _ in pool], ["synthetic"])
        self.assertEqual(receipt["excluded_from_sgd_only"][0]["id"], "empty")
        self.assertEqual(fit_normalization([(m, a), (empty_meta, empty_arrays)])["embedding"]["n"], 32)
        # Common pool excludes a clip if any mode lacks supervision (coordinator clarification).
        empty_arrays["supervision_valid"][0] = True
        pool, receipt = loss_sampling_pool([(m, a), (empty_meta, empty_arrays)])
        self.assertEqual(len(pool), 1)
        self.assertEqual(receipt["excluded_from_sgd_only"][0]["empty_modes"], ["difference"])
        with self.assertRaisesRegex(ValueError, "no nonempty"):
            loss_sampling_pool([(empty_meta, empty_arrays)])

    def test_fractional_targets_not_rounded(self):
        np.testing.assert_allclose(soft_targets(np.array([2.5, 3., 3.5, 4.]), [3.25]), [.25, .75, .75, .25])

    def test_closed_unknown_both_positive_and_negative_support(self):
        m, _ = synthetic()
        support = np.array([[6., 7.], [9., 10.], [7., 7.], [9., 9.], [5., 6.], [10., 11.]])
        np.testing.assert_array_equal(interval_mask(support, m), [False, False, False, False, True, True])
        np.testing.assert_array_equal(eligible_boundaries(m), [3.25, 14.])

    def test_unknown_boundary_does_not_create_soft_target(self):
        m, _ = synthetic()
        np.testing.assert_array_equal(soft_targets(np.array([8., 8.5, 9.]), eligible_boundaries(m)), [0, 0, 0])

    def test_unlabeled_gap_support_and_clip_edges(self):
        m, _ = synthetic()
        m["segments"] = [{"start_s": 0, "end_s": 4}, {"start_s": 6, "end_s": 16}]
        m["unknown_intervals_closed_s"] = []
        m["boundary_times_s"] = [0, 5, 16]
        np.testing.assert_array_equal(interval_mask(np.array([[3, 6], [4, 5], [6, 7], [2, 3]]), m), [False, False, True, True])
        self.assertEqual(len(eligible_boundaries(m)), 0)

    def test_train_only_normalization_and_invalid_samples(self):
        m, a = synthetic()
        a["difference"][0] = 1e9
        norm = fit_normalization([(m, a)])
        np.testing.assert_allclose(norm["difference"]["mean"], a["difference"][1:].mean(0), atol=1e-7)
        self.assertEqual(norm["difference"]["n"], 15)
        with self.assertRaises(ValueError):
            fit_normalization([({**m, "split": "validation"}, a)])
        inp = tensor_inputs(a, norm, "cpu")["difference"]
        self.assertTrue(torch.all(inp[0, :, 0] == 0))

    def test_feature_validity_distinct_from_supervision(self):
        _, a = synthetic()
        self.assertFalse(mode_mask(a, "difference")[0])
        self.assertTrue(mode_mask(a, "embedding")[0])
        self.assertTrue(mode_mask(a, "fusion")[0])
        a["embedding_valid"][0] = False
        self.assertFalse(mode_mask(a, "fusion")[0])

    def test_npz_timestamp_and_support_validation(self):
        m, a = synthetic()
        raw = {k: v for k, v in a.items() if k not in ("supervision_valid", "targets")}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / m["feature_path"]
            np.savez(path, **raw)
            result = load_features(folder, m)
            np.testing.assert_array_equal(result["timestamps_s"], a["timestamps_s"])
            raw["timestamps_s"] = raw["timestamps_s"].copy()
            raw["timestamps_s"][1] = raw["timestamps_s"][0]
            np.savez(path, **raw)
            with self.assertRaises(ValueError):
                load_features(folder, m)


class EvaluationTests(unittest.TestCase):
    def test_maximum_cardinality_not_nearest_greedy(self):
        self.assertEqual(len(match_boundaries([.9, 1.9], [0, 1], 1)), 2)
        self.assertEqual(len(match_boundaries([0, .1, .2], [0], 1)), 1)

    def test_matching_against_exhaustive_small_graphs(self):
        # Exhaustive bipartite maximum cardinality checks the sorted algorithm independently.
        def brute(p, r):
            best = 0
            for count in range(min(len(p), len(r)) + 1):
                for pi in itertools.combinations(range(len(p)), count):
                    for ri in itertools.permutations(range(len(r)), count):
                        if all(abs(p[i] - r[j]) <= 1 for i, j in zip(pi, ri)):
                            best = count
            return best
        rng = np.random.default_rng(23)
        for _ in range(80):
            p = rng.choice(np.arange(10) / 2, size=4, replace=False)
            r = rng.choice(np.arange(10) / 2, size=4, replace=False)
            self.assertEqual(len(match_boundaries(p, r, 1)), brute(p, r))

    def test_peaks_nms_mask_plateau_and_edges(self):
        t = np.arange(9, dtype=float)
        scores = np.array([1, .1, .9, .9, .1, .8, .1, .7, 1])
        valid = np.ones(9, bool)
        self.assertEqual(peaks(t, scores, valid, .5), [2, 5])
        valid[2] = False
        self.assertEqual(peaks(t, scores, valid, .5), [5])

    def test_validation_only_selection_and_tie_break(self):
        m, a = synthetic("validation")
        scores = {m["id"]: np.zeros(16)}
        best, _ = select_threshold([(m, a)], scores, "fusion")
        self.assertEqual(best["threshold"], .9)
        with self.assertRaises(ValueError):
            select_threshold([({**m, "split": "test"}, a)], scores, "fusion")

    def test_false_positives_shifts_and_short_subset(self):
        m, a = synthetic("validation")
        scores = np.zeros(16)
        scores[[3, 5, 14]] = 1
        result = score_split([(m, a)], {m["id"]: scores}, .5, "fusion")
        self.assertEqual(result["micro"]["1"]["tp"], 2)
        self.assertEqual(result["micro"]["1"]["fp"], 1)
        self.assertEqual(result["short_events"]["1"]["count"], 1)
        self.assertEqual(result["short_events"]["1"]["missed"], 0)
        self.assertAlmostEqual(result["per_clip"][0]["metrics"]["1"]["shifts_s"][0], -.15)

    def test_embedding_change_invalid_previous_and_support(self):
        m, a = synthetic()
        a["embedding_valid"][4] = False
        raw, valid, support = baseline_raw(a, "embedding_change_peak")
        self.assertFalse(valid[0])
        self.assertFalse(valid[4])
        self.assertFalse(valid[5])
        self.assertAlmostEqual(support[2, 0], a["timestamps_s"][1])


class CheckpointTests(unittest.TestCase):
    def test_all_modes_preserve_length_and_cpu_replay(self):
        torch.set_num_threads(2)
        m, a = synthetic()
        norm = fit_normalization([(m, a)])
        with tempfile.TemporaryDirectory() as folder:
            for mode in ("difference", "embedding", "fusion"):
                path = Path(folder) / mode / "checkpoint.pt"
                device = "cuda" if torch.cuda.is_available() else "cpu"
                fit_one([(m, a)], norm, mode, 104, 3, device, path, {"synthetic": True})
                model, c = restore_checkpoint(path)
                with torch.no_grad():
                    first = model(tensor_inputs(a, c["normalization"], "cpu"))
                self.assertEqual(tuple(first.shape), (16,))
                scores, replay = predict_ensemble([path], [(m, a)], device)
                self.assertLessEqual(replay["cpu_replay_max_abs_error"], 1e-5)
                self.assertEqual(c["optimizer_config"]["lr"], .001)
                self.assertEqual(c["updates"], 3)
                self.assertIn("optimizer", c)
                self.assertEqual(len(scores[m["id"]]), 16)


if __name__ == "__main__":
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout, verbosity=2))
