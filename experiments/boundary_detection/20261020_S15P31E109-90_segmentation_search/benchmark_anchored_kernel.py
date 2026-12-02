"""Synthetic arithmetic/runtime probe only;no video features or detector scores."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time
import numpy as np
import psutil
from anchored_profile_dtw import anchored_distances
from search import HERE, ROOT, sha, dump


def main():
    out = HERE/'diagnostics/20261020_anchored_kernel_synthetic_v1'
    assert not out.exists()
    out.mkdir()
    sources = {name: sha(HERE/name) for name in ['benchmark_anchored_kernel.py', 'anchored_profile_dtw.py']}
    rng = np.random.default_rng(47)
    query = rng.uniform(0, 1, (256, 17, 8))
    reference = rng.uniform(0, 1, (256, 17, 8))
    launch = json.loads((HERE/'pipeline_receipts/20261020_regional_joint_launch.json').read_text(encoding='utf-8'))
    active = []
    for name, record in launch['processes'].items():
        try:
            process = psutil.Process(record['pid'])
            if process.is_running() and process.create_time() == record['create_time'] and process.cmdline() == record['command']:
                active.append(dict(name=name, **record))
        except psutil.NoSuchProcess:
            pass
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes=sources, seed=47, query_shape=list(query.shape), reference_shape=list(reference.shape),
        dtype='float64', bands=[0, 1, 2], repetitions=3, block_size=64,
        python=platform.python_version(), numpy=np.__version__, concurrent_verified_jobs=active,
        scope='Synthetic kernel runtime/consistency only. No video,feature-cache,label,score,prediction or hyperparameter selection. Concurrent jobs and hot-cache effects prevent full-run runtime guarantees.',
        completed_detector_benchmark=False, new_model_forwards=0, new_decoded_frames=0, paid_calls=0)
    dump(out/'protocol.json', protocol)
    try:
        rows = []; arrays = {}
        for band in protocol['bands']:
            durations = []; saved = None
            for repeat in range(3):
                started = time.perf_counter()
                values = anchored_distances(query, reference, band, block_size=64)
                durations.append(time.perf_counter()-started)
                if saved is not None:
                    np.testing.assert_array_equal(values, saved)
                saved = values
            arrays[band] = saved
            median = float(np.median(durations))
            rows.append(dict(band=band, pair_distances=256*256, repetitions_s=durations,
                median_seconds=median, pair_distances_per_second=256*256/median,
                output_sha256=hashlib.sha256(saved.tobytes()).hexdigest()))
        flat = np.sum((query.reshape(256, 136)[:, None]-reference.reshape(256, 136)[None])**2, axis=-1)
        error = float(np.max(abs(flat-arrays[0])))
        assert error <= 2e-12
        center = np.sum((query[:, None, 8]-reference[None, :, 8])**2, axis=-1)
        assert np.all(arrays[2] >= center-1e-12) and np.all(arrays[2] <= arrays[1]+1e-12) and np.all(arrays[1] <= arrays[0]+1e-12)
        assert all(sha(HERE/name) == value for name, value in sources.items())
        dump(out/'validation.json', dict(status='synthetic_kernel_probe_passed', results=rows,
            zero_band_maximum_squared_l2_error=error, monotone_band_costs=True, center_lower_bound=True,
            source_hashes=sources, protocol_sha256=sha(out/'protocol.json'),
            completed_detector_benchmark=False, new_model_forwards=0, new_decoded_frames=0, paid_calls=0))
        print(json.dumps(rows), flush=True)
    except Exception as error:
        dump(out/'failure.json', dict(status='failed_preserve_partial_synthetic_probe',
            exception_type=type(error).__name__, message=str(error), paid_calls=0))
        raise


if __name__ == '__main__':
    main()
