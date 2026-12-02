"""Actual-input alignment integration proof;not a detector run or performance claim."""
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from anchored_profile_model import AnchoredProfiles, nearest_aligned
from anchored_profile_dtw import anchored_distances
from verify_anchored_curves import independent_sequence, full_grid_distances
from activity_fusion import profile_ratio


def main():
    target = HERE/'diagnostics/20261020_anchored_integration_v1'
    assert not target.exists(); target.mkdir()
    names = ['anchored_profile_model.py', 'anchored_profile_dtw.py', 'verify_anchored_curves.py',
             'probe_anchored_profiles.py', 'config_anchored_profiles.json', 'ANCHORED_PROFILE_PROTOCOL.md']
    protocol = dict(created_before_computation=True,
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in names}, fixed_query='first frozen input in its heldout fold',
        sample_indices='first eligible lag-window point,midpoint,last eligible point;no query GT used',
        completed_detector_benchmark=False, new_model_forwards=0, paid_calls=0)
    dump(target/'protocol.json', protocol)
    cfg = json.loads((HERE/'config_anchored_profiles.json').read_text())
    archive = QueryScoreArchive(cfg['score_archive_run']); models = AnchoredProfiles(archive, cfg)
    items = archive.protocol['inputs']; vid = items[0]['id']; fold = archive.protocol['fold_by_video'][vid]
    vectors = 0
    for v in models.times:
        for window in [2, 4]:
            expected = independent_sequence(models.data[v, 'joint75', window])
            np.testing.assert_array_equal(models.sequences[v, window], expected); vectors += 1
            for rep in models.bands:
                np.testing.assert_array_equal(models.native_times(v, rep), models.times[v][::2])
    records = []; maxerror = ratioerror = 0.
    with threadpool_limits(limits=2):
        for window in [2, 4]:
            indices = [window*2, (len(models.times[vid][::2])-1)//2, len(models.times[vid][::2])-1-window*2]
            query = models.sequences[vid, window][::2][indices]
            for mode in ['uniform', 'proposals']:
                for rep, band in models.bands.items():
                    pairs = []; start = time.perf_counter(); distance_count = 0
                    for ref in models.references[fold, vid]:
                        bank = models.banks[fold, ref, window, mode]; values = models.sequences[ref, window]
                        sides = []
                        for field in ['positive_indices', 'background_indices']:
                            refs = values[bank[field]]
                            actual = anchored_distances(query, refs, band)
                            expected = np.asarray([full_grid_distances(q, refs, band) for q in query])
                            err = float(np.max(abs(actual-expected))); assert err <= 1e-11
                            maxerror = max(maxerror, err); distance_count += actual.size
                            sides.append(nearest_aligned(query, refs, band))
                        pairs.append(tuple(sides))
                    ratio, neutral = profile_ratio(pairs)
                    if band == 0:
                        old = models.curves[fold, vid, 'joint75', window, mode]['native'][::2][indices]
                        err = float(np.max(abs(ratio-old))); assert err <= 5e-8
                        ratioerror = max(ratioerror, err)
                    row = dict(window_s=window, negative_mode=mode, representation=rep, sampled_query_indices=indices,
                        references=len(models.references[fold, vid]), distance_pairs=distance_count,
                        elapsed_seconds=time.perf_counter()-start, neutral_samples=neutral)
                    records.append(row); print(json.dumps(row), flush=True)
        # Full native grid of one actual pair:runtime evidence,not a detector score.
        ref = models.references[fold, vid][0]; bank = models.banks[fold, ref, 2, 'uniform']
        query = models.sequences[vid, 2][::2]; refs = models.sequences[ref, 2][bank['background_indices']]
        timings = []
        for band in [0, 1, 2]:
            start = time.perf_counter(); values = anchored_distances(query, refs, band)
            timings.append(dict(band=band, query_count=len(query), reference_count=len(refs),
                distance_pairs=values.size, elapsed_seconds=time.perf_counter()-start))
    assert all(sha(HERE/n) == h for n, h in protocol['source_hashes'].items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    result = dict(status='actual_input_integration_passed_not_detector_benchmark',
        protocol_sha256=sha(target/'protocol.json'), joint_sequence_arrays_exact=vectors,
        videos=32, bank_records=len(models.bank_records), reference_pools=len(models.reference_records),
        fixed_query_video=vid, outer_fold=fold, sampled_conditions=records, single_pair_native_timings=timings,
        maximum_independent_full_grid_distance_error=maxerror, maximum_diagonal_archived_ratio_error=ratioerror,
        model_receipt=models.receipt, completed_detector_benchmark=False, new_model_forwards=0, paid_calls=0,
        scope='64 real joint arrays reordered independently;three deterministic samples of one heldout query across every permitted reference/window/background/band. One pair native runtime only. No detector prediction,configuration ranking,encoder or label edit.')
    dump(target/'validation.json', result)
    print(json.dumps({k: v for k, v in result.items() if k != 'model_receipt'}), flush=True)


if __name__ == '__main__':
    main()
