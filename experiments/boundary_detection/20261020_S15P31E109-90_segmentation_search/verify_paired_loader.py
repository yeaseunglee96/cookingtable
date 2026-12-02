"""Exercise actual PairedProfiles loader and one complete native query curve."""
import gzip
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from paired_profile_model import PairedProfiles
from paired_reference_pool import METHODS


def main():
    target = HERE/'diagnostics/20261020_paired_loader_v1'; assert not target.exists()
    names = ['verify_paired_loader.py', 'paired_profile_model.py', 'paired_reference_pool.py', 'config_paired_profiles.json']
    started = time.perf_counter(); cfg = json.loads((HERE/'config_paired_profiles.json').read_text())
    archive = QueryScoreArchive(cfg['score_archive_run']); models = PairedProfiles(archive, cfg)
    assert len(models.curves) == 512
    count = 0
    for vid in models.times:
        for window in [2, 4]:
            for rep in METHODS:
                assert models.data[vid, rep, window] is models.data[vid, 'joint75', window]; count += 1
    assert count == 320
    old = HERE/'runs'/cfg['joint_endpoint_curve_source_run']; curves = 0
    with gzip.open(old/'directed_score_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['representation'] != 'joint75': continue
            key = row['outer_fold'], row['video_id'], 'joint75', row['profile_window_s'], row['negative_mode']
            np.testing.assert_array_equal(models.curves[key]['native'], row['native_scores'])
            np.testing.assert_array_equal(models.curves[key]['candidate'], row['candidate_scores'])
            assert models.curves[key]['neutral_frames'] == row['neutral_frames']; curves += 1
    assert curves == 512
    source = HERE/'diagnostics/20261020_paired_reference_integration_v1/validation.json'
    probe = json.loads(source.read_text(encoding='utf-8'))
    assert probe['status'] == 'sampled_real_input_integration_passed_not_detector_benchmark'
    vid, fold = probe['fixed_query_video'], probe['outer_fold']
    expected = next(r for r in probe['conditions'] if r['window_s'] == 2 and r['negative_mode'] == 'uniform')
    maximum = 0.; shapes = {}
    with threadpool_limits(limits=2):
        for rep in METHODS:
            row = models.query(fold, vid, rep, 2, 'uniform')
            assert len(row['native']) == len(models.times[vid])
            assert np.isfinite(row['native']).all() and np.all((row['native'] >= 0) & (row['native'] <= 1))
            np.testing.assert_array_equal(row['candidate'], np.interp(archive.anchors[fold, vid], models.times[vid], row['native']))
            error = float(np.max(abs(row['native'][expected['query_indices']]-expected['paired_scores'][rep])))
            assert error <= 1e-10; maximum = max(maximum, error)
            shapes[rep] = dict(native=len(row['native']), candidates=len(row['candidate']))
    assert len(models.curves) == 517
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in archive.protocol['inputs'])
    target.mkdir()
    receipt = dict(status='actual_loader_and_sampled_query_passed_not_detector_benchmark',
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in names}, probe_validation_sha256=sha(source),
        old_joint75_curves_exact=curves, full_joint_profile_aliases_exact=count,
        query_video=vid, outer_fold=fold, window_s=2, negative_mode='uniform', actual_native_query_shapes=shapes,
        sampled_values_checked=15, maximum_actual_loader_vs_independent_probe_error=maximum,
        model_receipt=models.receipt, elapsed_seconds=time.perf_counter()-started,
        completed_detector_benchmark=False, new_model_forwards=0, paid_calls=0,
        scope='All5x32x2 profile aliases and512 inherited curves exact. Actual one complete query computes all5 variants;15 native values match prior independent scalar probe. All native interpolations checked,not all native distances independently recomputed. No decoder or F1/IoU.')
    dump(target/'validation.json', receipt)
    print(json.dumps({k: v for k, v in receipt.items() if k != 'model_receipt'}), flush=True)


if __name__ == '__main__': main()
