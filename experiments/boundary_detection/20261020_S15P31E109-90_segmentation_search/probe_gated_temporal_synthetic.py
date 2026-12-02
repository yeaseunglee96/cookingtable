"""Exercise new fixed layouts/loader using synthetic signed gates and sparse integrals."""
import io
import hashlib
import json
import subprocess
import numpy as np
from gated_appearance_temporal import load_moments, descriptor, VIEWS, WINDOWS
from verify_temporal_bin_cache import overlap_weights
from search import HERE, ROOT, sha, dump


def main():
    names = ['probe_gated_temporal_synthetic.py', 'gated_appearance_temporal.py', 'motion_temporal_features.py',
             'segment_template_energy.py', 'temporal_bin_features.py', 'verify_temporal_bin_cache.py', 'GATED_APPEARANCE_INPUT_PROTOCOL.md']
    for name in names:
        rel = (HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+rel], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', rel], cwd=ROOT).strip()
    rng = np.random.default_rng(90);n = 9;times = np.arange(n)/4;duration = 2.23
    x = rng.normal(size=(n, 512)).astype(np.float32);activity = rng.uniform(size=(n, 16));activity[0] = 0
    gate = np.repeat(activity, 32, axis=1)
    arrays = dict(active=(x*gate).astype(np.float32), quiet=(x*(1-gate)).astype(np.float32), content=x)
    arrays['paired'] = np.concatenate([arrays['active'], arrays['quiet']], axis=1)
    buffer = io.BytesIO();np.savez_compressed(buffer, times=times, **arrays);buffer.seek(0)
    moments = load_moments(buffer, duration)
    centers = np.asarray([0, .13, .765, 1.41, duration]);edges = np.r_[times, duration];weights = np.diff(edges)
    rows = [];normalizers = {};coordinates = 0;maximum = 0.
    for kind, raw in arrays.items():
        raw = raw.astype(float);mu = np.average(raw, axis=0, weights=weights)
        variance = float(np.average(np.einsum('ij,ij->i', raw-mu, raw-mu), weights=weights));scale = np.sqrt(variance) if variance > 1e-12 else 1.
        m = moments[kind];np.testing.assert_allclose(m.center, mu, atol=1e-12, rtol=0)
        np.testing.assert_allclose([m.variance, m.scale], [variance, scale], atol=1e-12, rtol=0)
        normalizers[kind] = dict(dimensions=raw.shape[1], variance=variance, scale=float(scale))
        normalized = (raw-mu)/scale
        for width in WINDOWS:
            means = (overlap_weights(edges, centers, width)@normalized).reshape(len(centers), 3, raw.shape[1])
            for mode in ['profile', 'contrast']:
                expected = (means-means.mean(axis=1, keepdims=True))/np.sqrt(3) if mode == 'contrast' else means/np.sqrt(3)
                expected = expected.reshape(len(centers), -1);actual = descriptor(m, centers, width, mode)
                np.testing.assert_allclose(actual, expected, atol=1e-9, rtol=0)
                error = float(np.max(abs(actual-expected)));coordinates += actual.size;maximum = max(maximum, error)
                rows.append(dict(view=kind+'_'+mode, half_width_s=width, shape=list(actual.shape), maximum_float64_error=error))
    assert len(rows) == 24 and {r['view'] for r in rows} == set(VIEWS) and coordinates == 230400
    output = HERE/'diagnostics/20261021_gated_temporal_synthetic_v1';output.mkdir(exist_ok=False)
    dump(output/'descriptor_checks.json', rows);dump(output/'normalizers.json', normalizers)
    dump(output/'receipt.json', dict(status='passed_synthetic_math_only',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={name: sha(HERE/name) for name in names}, seed=90, synthetic_frames=n, centers=len(centers),
         raw_normalizers_independently_rebuilt=4, full_arrays_compared=24, coordinates_compared=coordinates,
         maximum_float64_error=maximum, outputs={name: sha(output/name) for name in ['descriptor_checks.json', 'normalizers.json']},
         real_feature_caches_used=False, full_cohort_adapter_checked=False, detector_benchmark_run=False, paid_calls=0))
    print(json.dumps(dict(status='passed_synthetic_math_only', arrays=24, coordinates=coordinates, maximum_error=maximum)), flush=True)


if __name__ == '__main__':main()
