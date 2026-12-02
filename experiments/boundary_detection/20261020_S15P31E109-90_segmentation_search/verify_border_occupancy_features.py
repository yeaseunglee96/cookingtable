"""Replay all decoded frame hashes/EMA;independent geometry at3 frames/video."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time
import cv2
import numpy as np
from search import HERE, ROOT, sha, dump
from border_occupancy_features import frames
from border_occupancy_reference import independent_features


def main(cache_id):
    assert Path(cache_id).name == cache_id and cache_id not in ['.', '..']
    folder = HERE/'feature_sets'/cache_id;target = folder/'independent_validation.json'
    assert not target.exists()
    start = time.perf_counter()
    protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
    validation = json.loads((folder/'validation.json').read_text(encoding='utf-8'))
    receipts = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
    cfg = protocol['config'];cv2.setNumThreads(1)
    assert validation['status'] == 'passed' and len(receipts) == len(protocol['inputs']) == 32
    assert sha(folder/'receipts.json') == validation['receipts_sha256']
    assert sha(HERE/'border_occupancy_features.py') == protocol['execution_source_sha256']
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    sources = {n: sha(HERE/n) for n in ['verify_border_occupancy_features.py', 'border_occupancy_reference.py', 'border_occupancy_features.py']}
    frame_count = samples = 0
    maximum = 0.
    try:
        for item in protocol['inputs']:
            row = receipts[item['id']]
            assert sha(ROOT/row['source']) == row['sha256'] and row['original_video_sha256'] == item['video_sha256']
            with np.load(ROOT/row['source']) as archive:
                arrays = {name: archive[name].copy() for name in ['times', 'occupancy', 'frame_sha256']}
            assert all(hashlib.sha256(value.tobytes()).hexdigest() == row['arrays_sha256'][name] for name, value in arrays.items())
            times, values, hashes = arrays['times'], arrays['occupancy'], arrays['frame_sha256']
            np.testing.assert_array_equal(times, np.arange(row['samples'])/cfg['fps'])
            assert values.shape == (row['samples'], 12) and hashes.shape == (row['samples'],)
            assert np.isfinite(values).all() and np.all((values >= 0) & (values <= 1))
            checkpoints = {0, row['samples']//2, row['samples']-1}
            assert len(checkpoints) == 3
            background = None
            alpha = 1-math.exp(-1/(cfg['fps']*cfg['background_seconds']))
            count = 0
            for index, frame in enumerate(frames(item, folder, cfg, 'audit')):
                assert index < row['samples'] and hashlib.sha256(frame.tobytes()).hexdigest() == hashes[index]
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float64)
                if background is None:
                    foreground = np.zeros(gray.shape, bool)
                    following = gray.copy()
                else:
                    foreground = abs(gray-background) > 20
                    following = (1-alpha)*background+alpha*gray
                if index in checkpoints:
                    expected = independent_features(frame, foreground)
                    error = float(np.max(abs(values[index]-expected)))
                    assert error <= 1e-7, (item['id'], index, error)
                    maximum = max(maximum, error);samples += 1
                background = following;count += 1
            assert count == row['samples'];frame_count += count
            print(json.dumps(dict(event='border_cache_audited', video_id=item['id'], all_frames_replayed=count,
                                  independently_checked_samples=3)), flush=True)
        assert frame_count == validation['new_decoded_frames'] and samples == 96
        assert all(sha(HERE/n) == h for n, h in sources.items())
        proof = dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(), videos=32,
            all_frame_hashes_replayed=frame_count, independent_geometry_frames=samples,
            independent_mask_family_checks=samples*3, independent_channel_values=samples*12,
            maximum_feature_error=maximum, source_hashes=sources,
            input_hashes={n: sha(folder/n) for n in ['protocol.json', 'validation.json', 'receipts.json']},
            elapsed_seconds=time.perf_counter()-start, new_decoded_frames=frame_count,
            new_model_forwards=0, paid_calls=0, detector_benchmark_complete=False,
            scope='All cached arrays/time grids and all reproduced BGR frame hashes;EMA replay through every frame.Three frames/video independently use SciPy morphology,scalar8-connected BFS and geometry sums.Shared FFmpeg decoder/OpenCV color conversions are not independently validated.Semantic mask accuracy and remaining frame geometries not verified.')
        dump(target, proof)
    except Exception as error:
        failure = folder/'independent_failure.json';assert not failure.exists()
        dump(failure, dict(status='failed_preserve_cache_and_audit_logs', exception_type=type(error).__name__,
             message=str(error), audited_frames=frame_count, audited_samples=samples, paid_calls=0))
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--cache-id', default='20261020_border_occupancy_4fps_v1')
    main(parser.parse_args().cache_id)
