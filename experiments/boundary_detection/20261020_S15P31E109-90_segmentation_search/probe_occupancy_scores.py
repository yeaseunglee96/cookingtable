"""Actual score generation plus independent checks; no detector metric evaluation."""
import argparse
from datetime import datetime, timezone
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from border_change_model import FrozenJointControls
from occupancy_motif_scores import OccupancyMotifScores, mix_supported
from occupancy_motifs import VIEWS
from probe_occupancy_motifs import direct_bins


def main(name):
    assert Path(name).name == name and name not in ['.', '..']
    out = HERE/'diagnostics'/name;out.mkdir(exist_ok=False)
    start = time.perf_counter()
    cfg = json.loads((HERE/'config_border_change.json').read_text(encoding='utf-8'))
    archive = QueryScoreArchive(cfg['score_archive_run'])
    model = OccupancyMotifScores(archive);old = FrozenJointControls(archive, cfg)
    # Reference descriptors use direct bin sums, not production cumulative sums.
    folder = HERE/'feature_sets/20261020_border_occupancy_4fps_v1'
    records = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
    reference = {};max_descriptor_error = 0.
    for vid, record in records.items():
        with np.load(ROOT/record['source']) as arrays:x = arrays['occupancy'].astype(np.float64)
        for window in [2, 4]:
            bins = direct_bins(x, 2*window)
            for view, order in itertools.product(VIEWS, ['signed', 'unordered']):
                z = bins[:, :, VIEWS[view]].copy();z -= z.mean(axis=1, keepdims=True)
                if order == 'unordered':z.sort(axis=1)
                z = z.reshape(len(x), -1)
                z /= np.maximum(np.sqrt(np.sum(z*z, axis=1)), .005*np.sqrt(z.shape[1]))[:, None]
                reference[vid, view, order, window] = z
                error = float(np.max(abs(z-model.data[vid, view, order, window]['descriptors'])))
                max_descriptor_error = max(error, max_descriptor_error)
                assert error <= 2e-9
    checks = [];native_samples = candidates = mixture_values = 0
    max_score_error = max_interp_error = max_mixture_error = 0.
    with threadpool_limits(limits=2), gzip.open(out/'native_scores.jsonl.gz', 'wt', encoding='utf-8', newline='\n') as stream:
        for fold, vid in itertools.product(range(4), sorted(records)):
            base = {o: old.score(fold, vid, dict(family='frozen_joint75', base_objective=o))
                    for o in ['boundary_f1', 'interval_iou']}
            for view, order, window in itertools.product(VIEWS, ['signed', 'unordered'], [2, 4]):
                key = fold, vid, view, order, window
                curve = model.query(*key);table = model.data[vid, view, order, window]
                indices = np.flatnonzero(table['valid']);sample = indices[[0, len(indices)//2, -1]]
                positive, negative = [], []
                for ref in model.references[fold, vid]:
                    bank = model.banks[ref, window];z = reference[ref, view, order, window]
                    positive.extend(z[bank['positive_indices']]);negative.extend(z[bank['background_indices']])
                positive, negative = np.array(positive), np.array(negative)
                query = reference[vid, view, order, window]
                sample_error = 0.
                for i in sample:
                    distances = []
                    for bank in [positive, negative]:
                        ds = np.sum((bank-query[i])**2, axis=1)
                        distances.append(np.sort(ds)[:3].mean())
                    total = sum(distances)
                    expected = distances[1]/total if total > 1e-12 else .5
                    error = abs(expected-curve['native'][i]);sample_error = max(sample_error, error)
                    assert error <= 2e-9, (key, int(i), error, distances)
                    native_samples += 1
                max_score_error = max(max_score_error, sample_error)
                anchors = archive.anchors[fold, vid];times = table['times']
                support = (anchors >= times[indices[0]]) & (anchors <= times[indices[-1]])
                np.testing.assert_array_equal(support, curve['supported'])
                # Explicit bracketing and linear weights, independent of np.interp.
                lo = np.clip(np.searchsorted(times, anchors[support], side='right')-1, 0, len(times)-2)
                fraction = (anchors[support]-times[lo])/(times[lo+1]-times[lo])
                expected = np.zeros(len(anchors))
                expected[support] = curve['native'][lo]*(1-fraction)+curve['native'][lo+1]*fraction
                error = float(np.max(abs(expected-curve['candidate'])))
                max_interp_error = max(max_interp_error, error);assert error <= 2e-12
                candidates += len(anchors)
                for objective, weight in itertools.product(base, [0., .25, .5, .75, 1.]):
                    actual = mix_supported(base[objective], curve['candidate'], support, weight)
                    direct = base[objective].copy()
                    direct[support] = base[objective][support]+weight*(expected[support]-base[objective][support])
                    error = float(np.max(abs(actual-direct)))
                    max_mixture_error = max(max_mixture_error, error);assert error <= 2e-12
                    np.testing.assert_array_equal(actual[~support], base[objective][~support])
                    mixture_values += len(actual)
                np.testing.assert_array_equal(mix_supported(None, curve['candidate'], support, 1), curve['candidate'])
                np.testing.assert_allclose(curve['candidate'], expected, atol=2e-12, rtol=0)
                checks.append(dict(outer_fold=fold, video_id=vid, view=view, order=order, half_window_s=window,
                    direct_distance_indices=sample.tolist(), maximum_sample_score_error=sample_error,
                    candidates=len(anchors), supported_candidates=int(support.sum()),
                    positive_examples=len(positive), negative_examples=len(negative),
                    neutral_complete_contexts=curve['neutral_complete_contexts']))
                stream.write(json.dumps(dict(outer_fold=fold, video_id=vid, view=view, order=order,
                    half_window_s=window, native_scores=curve['native'].tolist(),
                    candidate_scores=curve['candidate'].tolist(), supported_candidates=support.tolist(),
                    neutral_complete_contexts=curve['neutral_complete_contexts']), separators=(',', ':'))+'\n')
            print(json.dumps(dict(event='occupancy_scores_checked', outer_fold=fold, video_id=vid)), flush=True)
    assert len(checks) == 1536 and native_samples == 4608
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in archive.protocol['inputs'])
    dump(out/'checks.json', checks)
    sources = ['occupancy_motifs.py', 'occupancy_motif_scores.py', 'probe_occupancy_scores.py',
               'test_occupancy_motif_scores.py', 'OCCUPANCY_SCORE_PREFLIGHT_PROTOCOL.md',
               'probe_occupancy_motifs.py', 'context_neighbor_pool.py']
    receipt = dict(status='passed', execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        created_utc=datetime.now(timezone.utc).isoformat(), source_hashes={n:sha(HERE/n) for n in sources},
        model_inputs=model.receipt, old_controls=old.receipt, score_archive=archive.receipt,
        native_curves=len(checks), native_score_values=sum(len(c['native']) for c in model.curves.values()),
        independently_checked_native_samples=native_samples, independently_checked_candidate_values=candidates,
        independently_checked_mixture_values=mixture_values,
        maximum_descriptor_error=max_descriptor_error, maximum_sample_score_error=max_score_error,
        maximum_interpolation_error=max_interp_error, maximum_mixture_error=max_mixture_error,
        outputs={n:sha(out/n) for n in ['checks.json', 'native_scores.jsonl.gz']},
        seconds=time.perf_counter()-start, new_decoded_frames=0, new_model_forwards=0, paid_calls=0,
        completed_detector_benchmark=False,
        scope='All384 descriptor tables independently reconstructed;sampled4608 native score points checked using direct squared differences/full sort. All candidate interpolation and stated mixtures checked. Remaining native score values not independently distance-recomputed. No detector evaluation or improvement claim.')
    dump(out/'receipt.json', receipt);print(json.dumps(receipt), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--name', required=True)
    args = parser.parse_args();path = HERE/'diagnostics'/args.name;existed = path.exists()
    try:
        main(args.name)
    except Exception as e:
        if not existed and path.exists():
            dump(path/'execution_failure.json', dict(status='failed_partial_preflight_preserved',
                exception_type=type(e).__name__, message=str(e), paid_calls=0))
        raise
