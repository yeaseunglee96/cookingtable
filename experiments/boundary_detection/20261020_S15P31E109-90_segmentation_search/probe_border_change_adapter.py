"""Gate on completed mask review, then verify every new score and mixture."""
import argparse
import itertools
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from border_change_model import BorderChanges
from border_change_reference import reference_changes, scalar_interpolation


TARGET = HERE/'diagnostics/20261020_border_change_adapter_v1'


def main():
    TARGET.mkdir(exist_ok=False);start = time.perf_counter()
    names = ['probe_border_change_adapter.py', 'border_change_model.py', 'border_change_scores.py',
        'border_change_reference.py', 'config_border_change.json', 'event_profile_model.py',
        'query_score_archive.py', 'search.py']
    sources = {n: sha(HERE/n) for n in names}
    cfg = json.loads((HERE/'config_border_change.json').read_text(encoding='utf-8'))
    assert not any(cfg[k] for k in ['paid_api_calls_allowed', 'new_encoder_training', 'new_trainable_head'])
    dump(TARGET/'protocol.json', dict(execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes=sources, scope='Independent score assembly only after feature audit and agent mask review;no boundary search or new F1/IoU.',
        new_model_forwards=0, paid_calls=0))
    archive = QueryScoreArchive(cfg['score_archive_run'])
    model = BorderChanges(archive, cfg)
    items = archive.protocol['inputs']
    assert len(items) == 32 and sum(len(i['boundaries']) for i in items) == 419
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    folder = HERE/'feature_sets'/cfg['feature_set']
    receipts = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
    references = {};curve_checks = [];native_values = signed_values = 0
    max_native = max_signed = max_scale = max_interpolation = max_mixture = 0.
    for item in items:
        vid = item['id'];row = receipts[vid];path = ROOT/row['source']
        assert sha(path) == row['sha256']
        with np.load(path) as data:
            occupancy = data['occupancy']
        for window, normalization in itertools.product(cfg['border_windows_s'], cfg['normalizations']):
            expected = reference_changes(occupancy, 4, window, normalization)
            actual = model.native[vid, window, normalization]
            np.testing.assert_array_equal(actual['times'], expected['times'])
            np.testing.assert_array_equal(actual['valid'], expected['valid'])
            signed_error = float(np.max(abs(actual['signed_differences']-expected['signed_differences'])))
            scale_error = float(np.max(abs(actual['scale']-expected['scale'])))
            assert signed_error <= 1e-9 and scale_error <= 1e-9
            max_signed = max(max_signed, signed_error);max_scale = max(max_scale, scale_error)
            signed_values += actual['signed_differences'].size
            for view in cfg['views']:
                error = float(np.max(abs(actual['scores'][view]-expected['scores'][view])))
                assert error <= 1e-9
                max_native = max(max_native, error);native_values += len(occupancy)
                curve_checks.append(dict(video_id=vid, window_s=window, normalization=normalization,
                    view=view, samples=len(occupancy), maximum_signed_error=signed_error,
                    maximum_scale_error=scale_error, maximum_score_error=error))
            references[vid, window, normalization] = expected
    interpolation_arrays = interpolation_values = mixture_arrays = mixture_values = 0
    choices = [(o, w) for o, w in itertools.product(cfg['base_objectives'], cfg['border_weights'])]+[(None, 1.)]
    for fold, item in itertools.product(range(4), items):
        vid = item['id'];anchors = archive.anchors[fold, vid]
        for view, normalization, window in itertools.product(cfg['views'], cfg['normalizations'], cfg['border_windows_s']):
            ref = references[vid, window, normalization]
            expected = scalar_interpolation(ref['times'], ref['scores'][view], anchors)
            actual_curve = model.native[vid, window, normalization]
            interpolated = np.interp(anchors, actual_curve['times'], actual_curve['scores'][view])
            error = float(np.max(abs(interpolated-expected)));assert error <= 1e-9
            max_interpolation = max(max_interpolation, error)
            interpolation_arrays += 1;interpolation_values += len(anchors)
            for objective, weight in choices:
                spec = dict(family='border_change', base_objective=objective, border_weight=weight,
                            view=view, normalization=normalization, border_window_s=window)
                actual = model.score(fold, vid, spec)
                if objective is None:
                    direct = expected
                else:
                    base = model.old.score(fold, vid, model.frozen[fold, objective])
                    direct = np.array([math.fsum([(1-weight)*float(a), weight*float(b)]) for a, b in zip(base, expected)])
                error = float(np.max(abs(actual-direct)));assert error <= 1e-9
                max_mixture = max(max_mixture, error);mixture_arrays += 1;mixture_values += len(actual)
    assert len(curve_checks) == 384 and interpolation_arrays == 1536 and mixture_arrays == 10752
    assert all(sha(HERE/n) == h for n, h in sources.items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    assert all(sha(ROOT/r['source']) == r['sha256'] for r in receipts.values())
    assert all(sha(HERE/'runs'/cfg['frozen_policy_run']/n) == h for n, h in model.receipt['frozen_source_hashes'].items())
    dump(TARGET/'curve_checks.json', curve_checks)
    proof = dict(status='passed', source_hashes=sources, adapter_inputs=model.receipt,
        videos=32, native_curve_tables=128, native_view_curves=384,
        independent_signed_values=signed_values, independent_native_scores=native_values,
        interpolation_arrays=interpolation_arrays, interpolation_values=interpolation_values,
        mixture_arrays=mixture_arrays, mixture_values=mixture_values,
        maximum_signed_error=max_signed, maximum_scale_error=max_scale, maximum_native_error=max_native,
        maximum_interpolation_error=max_interpolation, maximum_mixture_error=max_mixture,
        curve_checks_sha256=sha(TARGET/'curve_checks.json'), elapsed_seconds=time.perf_counter()-start,
        labels_and_features_unchanged=True, boundary_search_executed=False, detector_benchmark_complete=False,
        new_decoded_frames=0, new_model_forwards=0, paid_calls=0,
        scope='All newly derived native signed changes/scales/view scores verified using convolution/ordered quantiles;all candidates use scalar interpolation and all unique score mixtures use scalar sums. Does not independently validate color semantics or remaining frame geometries. No new boundary F1/IoU.')
    dump(TARGET/'receipt.json', proof)
    print(json.dumps({k: v for k, v in proof.items() if k not in ['source_hashes', 'adapter_inputs']}), flush=True)


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    existed = TARGET.exists()
    try:
        main()
    except Exception as error:
        if not existed and TARGET.exists():
            dump(TARGET/'failure.json', dict(status='failed_preserve_partial_probe', exception_type=type(error).__name__, message=str(error)))
        raise
