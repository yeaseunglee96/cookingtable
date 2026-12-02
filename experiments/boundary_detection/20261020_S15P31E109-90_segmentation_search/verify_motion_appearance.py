"""Separate saved-output replay of every fixed motion-appearance coordinate."""
import json
from pathlib import Path
import numpy as np
from motion_appearance_sources import MotionAppearanceSources, read
from probe_motion_appearance_geometry import raster_matrix
from search import HERE, ROOT, sha, dump


def main():
    folder = HERE/'feature_sets/20261021_motion_gated_appearance_v1'
    target = folder/'independent_validation.json';assert not target.exists()
    inputs = MotionAppearanceSources();p = read(folder/'protocol.json');v = read(folder/'validation.json')
    assert v['status'] == 'native_derivation_passed_separate_replay_pending'
    assert p['source_receipt'] == inputs.receipt and p['inputs'] == list(inputs.items.values())
    assert all(sha(HERE/n) == h for n, h in p['source_hashes'].items())
    records = read(folder/'receipts.json');assert set(records) == set(inputs.items)
    checks = [];coordinates = frames = 0;maximum = conservation = 0.
    for vid, record in sorted(records.items()):
        ar, mr = inputs.appearance[vid], inputs.flow[vid]
        assert sha(ROOT/record['source']) == record['sha256']
        with np.load(ROOT/ar['source']) as f:x = f['positioned'].astype(float);at = f['times'].copy()
        with np.load(ROOT/mr['source']) as f:activity = f['motion'][:, :, 8].astype(float);times = f['times'].copy()
        np.testing.assert_array_equal(at, np.arange(len(at))/2)
        np.testing.assert_array_equal(times, np.arange(len(times))/4)
        assert len(times)-2*len(at) in [-1, 0, 1] and np.all((activity >= 0) & (activity <= 1))
        held = x[[min(i//2, len(at)-1) for i in range(len(times))]]
        weights = raster_matrix(inputs.geometry[vid]);gates = np.zeros((len(times), 16))
        # Explicit accumulation,independent of production matrix multiply/reduction.
        for tile in range(16):
            for cell in range(16):gates[:, tile] += activity[:, cell]*weights[tile, cell]
        active = held*np.repeat(gates, 32, axis=1)
        quiet = held*np.repeat(np.maximum(weights.sum(axis=1)[None, :]-gates, 0), 32, axis=1)
        expected = dict(active=active, quiet=quiet, paired=np.concatenate([active, quiet], axis=1),
                        content=held*np.repeat(weights.sum(axis=1), 32)[None, :])
        error = 0.;count = 0
        with np.load(ROOT/record['source']) as f:
            assert set(f.files) == {'times', 'active', 'quiet', 'paired', 'content'}
            np.testing.assert_array_equal(f['times'], times)
            for view, value in expected.items():
                saved = f[view];assert saved.dtype == np.float32 and saved.shape == value.shape and np.isfinite(saved).all()
                np.testing.assert_allclose(saved.astype(float), value, atol=1e-6, rtol=0)
                error = max(error, float(np.max(abs(saved.astype(float)-value))));count += saved.size
            gap = float(np.max(abs(f['active'].astype(float)+f['quiet'].astype(float)-f['content'].astype(float))))
            assert gap <= 1e-6
            np.testing.assert_array_equal(f['paired'], np.concatenate([f['active'], f['quiet']], axis=1))
        checks.append(dict(video_id=vid, frames=len(times), coordinates=count, maximum_error=error,
                           maximum_conservation_error=gap, cache_sha256=record['sha256'], actual_time_arrays_exact=True))
        coordinates += count;frames += len(times);maximum = max(maximum, error);conservation = max(conservation, gap)
        print(json.dumps(dict(event='motion_appearance_saved_replayed', videos=len(checks), video_id=vid)), flush=True)
    assert len(checks) == 32 and frames == 35524 and coordinates == 90941440
    assert inputs.unchanged() and all(sha(ROOT/r['source']) == r['sha256'] for r in records.values())
    dump(folder/'replay_checks.json', checks)
    dump(target, dict(status='passed_feature_replay_only', videos=32, frames=frames, saved_coordinates_checked=coordinates,
         maximum_float32_error=maximum, maximum_active_quiet_conservation_error=conservation,
         input_hashes={n: sha(folder/n) for n in ['protocol.json', 'receipts.json', 'validation.json']},
         source_hashes={n: sha(HERE/n) for n in ['verify_motion_appearance.py', 'motion_appearance_sources.py', 'probe_motion_appearance_geometry.py', 'search.py']},
         outputs={'replay_checks.json': sha(folder/'replay_checks.json')}, actual_time_arrays_checked=True,
         detector_benchmark_run=False, new_encoder_forwards=0, new_trainable_heads=0, paid_calls=0,
         scope='Separate-process replay from fully published source caches,independent raster geometry/explicit cell accumulation,all saved coordinates and nominal times. Not video re-decode,physical activity validation or detector accuracy.'))


if __name__ == '__main__':main()
