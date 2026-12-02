"""Derive fixed motion-gated frozen appearance;not a detector benchmark."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import numpy as np
from motion_appearance_sources import MotionAppearanceSources
from motion_appearance_geometry import gate_projected_tiles
from motion_appearance_timing import appearance_hold_indices
from probe_motion_appearance_geometry import raster_matrix
from search import HERE, ROOT, sha, dump

NAME = '20261021_motion_gated_appearance_v1'
VIEWS = dict(active=512, quiet=512, paired=1024, content=512)
SOURCES = ['derive_motion_appearance.py', 'motion_appearance_sources.py', 'motion_appearance_geometry.py',
           'motion_appearance_timing.py', 'probe_motion_appearance_geometry.py', 'MOTION_GATED_APPEARANCE_PROTOCOL.md', 'search.py']


def main():
    for name in SOURCES:
        rel = (HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+rel], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', rel], cwd=ROOT).strip(), 'Commit source before execution'
    inputs = MotionAppearanceSources()
    folder = HERE/'feature_sets'/NAME;folder.mkdir(exist_ok=False);(folder/'features').mkdir()
    sources = {n: sha(HERE/n) for n in SOURCES}
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),
                    execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                    source_hashes=sources, inputs=list(inputs.items.values()), source_receipt=inputs.receipt,
                    views=VIEWS, sample_fps=4, appearance_sample_fps=2, numpy=np.__version__, label_inputs=0,
                    new_encoder_forwards=0, new_trainable_heads=0, paid_calls=0, detector_metrics_computed=False)
    dump(folder/'protocol.json', protocol);records = {};total = coordinates = 0;maximum = serialization = 0.
    for vid, item in sorted(inputs.items.items()):
        ar, mr = inputs.appearance[vid], inputs.flow[vid]
        with np.load(ROOT/ar['source']) as f:appearance = f['positioned'].astype(float);at = f['times'].copy()
        with np.load(ROOT/mr['source']) as f:motion = f['motion'].copy();times = f['times'].copy()
        assert appearance.shape == (ar['samples'], 512) and motion.shape == (mr['samples'], 16, 25)
        indices = appearance_hold_indices(at, times)
        np.testing.assert_array_equal(indices, [min(i//2, len(at)-1) for i in range(len(times))])
        assert np.isfinite(motion).all() and np.isfinite(appearance).all()
        x = appearance[indices];activity = motion[:, :, 8].astype(float)
        gates = gate_projected_tiles(x.reshape(len(times), 16, 32)*4, activity, inputs.geometry[vid])
        arrays = {key: gates[key].reshape(len(times), 512) for key in ['active', 'quiet', 'content']}
        arrays['paired'] = np.concatenate([arrays['active'], arrays['quiet']], axis=1)
        # Independent geometry raster and explicit reduction;do not reuse production matrix.
        raster = raster_matrix(inputs.geometry[vid]);mapped = np.sum(activity[:, None, :]*raster[None, :, :], axis=2)
        content = raster.sum(axis=1)
        expected = dict(active=x*np.repeat(mapped, 32, axis=1),
                        quiet=x*np.repeat(np.maximum(content[None, :]-mapped, 0), 32, axis=1),
                        content=x*np.repeat(content, 32)[None, :])
        expected['paired'] = np.concatenate([expected['active'], expected['quiet']], axis=1)
        count = 0;error = serialized_error = 0.;stored = {}
        for view, dimensions in VIEWS.items():
            a = arrays[view];assert a.shape == (len(times), dimensions)
            np.testing.assert_allclose(a, expected[view], atol=1e-9, rtol=0)
            error = max(error, float(np.max(abs(a-expected[view]))))
            stored[view] = a.astype(np.float32)
            serialized_error = max(serialized_error, float(np.max(abs(stored[view].astype(float)-expected[view]))))
            count += a.size
        assert serialized_error <= 1e-6
        target = folder/'features'/(vid+'.npz');np.savez_compressed(target, times=times, **stored)
        records[vid] = dict(source=target.relative_to(ROOT).as_posix(), sha256=sha(target), samples=len(times),
                            appearance_sha256=ar['sha256'], motion_sha256=mr['sha256'],
                            coordinates_independently_compared=count, maximum_float64_error=error,
                            maximum_float32_serialization_error=serialized_error,
                            final_nominal_hold_s=float(times[-1]-at[-1]),
                            terminal_target_without_new_appearance_sample=int(len(times)>2*len(at)))
        total += len(times);coordinates += count;maximum = max(maximum, error);serialization = max(serialization, serialized_error)
        dump(folder/'receipts.json', records)
        print(json.dumps(dict(event='motion_appearance_derived', videos=len(records), video_id=vid, samples=len(times))), flush=True)
    assert len(records) == 32 and total == 35524 and coordinates == 35524*sum(VIEWS.values())
    assert inputs.unchanged() and all(sha(HERE/n) == h for n, h in sources.items())
    dump(folder/'validation.json', dict(status='native_derivation_passed_separate_replay_pending', videos=32,
         native_frames=total, coordinates_independently_compared=coordinates, maximum_float64_error=maximum,
         maximum_float32_serialization_error=serialization, inputs_unchanged=True, source_hashes=sources,
         detector_benchmark_run=False, label_inputs=0, new_encoder_forwards=0, new_trainable_heads=0, paid_calls=0))
    print(json.dumps(dict(status='native_derivation_passed_separate_replay_pending', videos=32, frames=total)), flush=True)


if __name__ == '__main__':main()
