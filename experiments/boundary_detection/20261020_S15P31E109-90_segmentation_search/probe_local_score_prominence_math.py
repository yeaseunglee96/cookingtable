"""Independent scalar preparation; no video, label, detector or model execution."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from local_score_prominence import local_score_prominence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scalar(times, scores, duration, radius, minimum_scale=.025):
    result = [[], [], []]
    for center, raw in zip(times, scores):
        lo, hi = max(0., center-radius), min(duration, center+radius)
        pieces = []
        for j, value in enumerate(scores):
            left = 0. if j == 0 else times[j]
            right = times[j+1] if j+1 < len(times) else duration
            weight = max(0., min(hi, right)-max(lo, left))
            if weight > 0:
                pieces.append((float(value), weight))
        total = math.fsum(w for v, w in pieces)
        cutoff = total*(.5-32*np.finfo(float).eps)
        values = sorted(set(v for v, w in pieces))
        median = next(v for v in values if math.fsum(w for x, w in pieces if x <= v) >= cutoff)
        deviation = math.fsum(w*abs(v-median) for v, w in pieces)/total
        delta = float(raw)-median
        result[0].append(.5+.5*delta/(abs(delta)+max(deviation, minimum_scale)))
        result[1].append(median)
        result[2].append(deviation)
    return [np.asarray(x) for x in result]


def main():
    out = HERE/'diagnostics/20261021_local_score_prominence_math_v1'
    assert not out.exists()
    names = ['local_score_prominence.py', 'probe_local_score_prominence_math.py', 'LOCAL_SCORE_PROMINENCE_PROTOCOL.md']
    for name in names:
        relative = (HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    sources = {n: sha(HERE/n) for n in names}
    rng = np.random.default_rng(90)
    checks = []
    max_error = 0.
    coordinates = 0
    for n in [2, 3, 9, 25, 61]:
        times = np.sort(rng.uniform(.001, 12.499, n))
        signals = {'constant': np.full(n, .4), 'tiny_noise': .4+rng.uniform(-1e-10, 1e-10, n),
                   'irregular': rng.uniform(.25, .75, n), 'low_absolute_pulse': np.full(n, .2)}
        signals['low_absolute_pulse'][n//2] = .3
        for kind, scores in signals.items():
            for radius in [2., 5., 10.]:
                got = local_score_prominence(times, scores, 12.5, radius)
                expected = scalar(times.tolist(), scores.tolist(), 12.5, radius)
                error = max(float(np.max(np.abs(a-z))) for a, z in zip(got, expected))
                assert error <= 1e-12
                max_error = max(max_error, error)
                if kind == 'constant':
                    np.testing.assert_array_equal(got[0], np.full(n, .5))
                if kind == 'tiny_noise':
                    assert np.max(np.abs(got[0]-.5)) < 5e-9
                shifted = local_score_prominence(times, scores+.1, 12.5, radius)
                np.testing.assert_allclose(got[0], shifted[0], atol=1e-12, rtol=0)
                # Split an existing constant score-hold cell. Its elapsed-time
                # measure stays identical although candidate count increases.
                inserted = (times[0]+times[1])/2
                split_times = np.insert(times, 1, inserted)
                split_scores = np.insert(scores, 1, scores[0])
                split = local_score_prominence(split_times, split_scores, 12.5, radius)
                for a, z in zip(got, split):
                    np.testing.assert_allclose(a, np.delete(z, 1), atol=1e-12, rtol=0)
                coordinates += n
                checks.append(dict(n=n, signal=kind, radius_s=radius, max_scalar_error=error,
                                   constant_cell_split_invariant=True, additive_offset_invariant=True,
                                   score_sha256=hashlib.sha256(got[0].astype('<f8').tobytes()).hexdigest()))
    base = ([1., 2.], [.2, .3], 3., 2., .025)
    invalid = [([1., 1.], [.2, .3], 3., 2., .025), ([2., 1.], [.2, .3], 3., 2., .025),
               ([0., 2.], [.2, .3], 3., 2., .025), ([1., 3.], [.2, .3], 3., 2., .025),
               ([1., 2.], [.2, float('nan')], 3., 2., .025), ([1., 2.], [.2, 1.1], 3., 2., .025),
               (*base[:3], 0., .025), (*base[:4], 0.), ([1.], [.2, .3], 3., 2., .025),
               (*base[:3], float('nan'), .025)]
    for args in invalid:
        try:
            local_score_prominence(*args)
        except AssertionError:
            pass
        else:
            raise AssertionError('Invalid input was accepted')
    assert len(checks) == 60 and coordinates == 1200
    assert all(sha(HERE/n) == h for n, h in sources.items())
    out.mkdir()
    (out/'checks.json').write_text(json.dumps(checks, indent=2)+'\n', encoding='utf-8')
    receipt = dict(status='passed_mathematical_preparation_only',
                   execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                   source_hashes=sources, transforms_checked=len(checks), output_arrays_checked=3*len(checks),
                   score_coordinates_checked=coordinates, all_output_coordinates_checked=3*coordinates,
                   maximum_scalar_error=max_error, invalid_inputs_rejected=len(invalid),
                   output_hashes={'checks.json': sha(out/'checks.json')}, numpy_version=np.__version__,
                   detector_benchmark=False, actual_saved_arrays_checked=0, new_encoder_forwards=0,
                   new_trainable_heads=0, paid_calls=0,
                   scope='Synthetic interval-overlap/median/deviation arithmetic and invariants only. No accuracy,actual video inference,GT use or completed detector result.')
    (out/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in receipt.items() if k not in ['source_hashes', 'output_hashes']}), flush=True)


if __name__ == '__main__':
    main()
