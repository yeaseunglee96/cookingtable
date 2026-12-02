"""Check count-derived hold indices independently;not actual feature fusion."""
import json
import subprocess
import numpy as np
from motion_appearance_timing import appearance_hold_indices
from search import HERE, ROOT, sha, dump


def main():
    dino = HERE/'feature_sets/20261020_dino_projected_set_states_v1/receipts.json'
    motion = HERE/'feature_sets/20261021_classical_motion_boundaries_v1/receipts.json'
    a = json.loads(dino.read_text(encoding='utf-8'));b = json.loads(motion.read_text(encoding='utf-8'))
    assert set(a) == set(b) and len(a) == 32
    output = HERE/'diagnostics/20261021_motion_appearance_timing_v1';output.mkdir(exist_ok=False)
    rows = []
    for vid in sorted(a):
        m = a[vid]['samples'];n = b[vid]['samples']
        actual = appearance_hold_indices(np.arange(m)/2, np.arange(n)/4)
        independent = np.asarray([min(i//2, m-1) for i in range(n)])
        np.testing.assert_array_equal(actual, independent)
        rows.append(dict(video_id=vid, appearance_frames=m, motion_frames=n,
                         count_difference=n-2*m, last_nominal_hold_s=(n-1)/4-(m-1)/2,
                         final_appearance_reuses=int(np.sum(actual == m-1)),
                         nominal_targets_checked=n))
    assert sum(r['nominal_targets_checked'] for r in rows) == 35524
    dump(output/'timing_checks.json', rows)
    dump(output/'receipt.json', dict(status='passed_count_derived_timing_math_only',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={n: sha(HERE/n) for n in ['motion_appearance_timing.py', 'probe_motion_appearance_timing.py', 'MOTION_APPEARANCE_TIMING_PROTOCOL.md']},
         input_hashes={p.relative_to(HERE).as_posix(): sha(p) for p in [dino, motion]},
         outputs={'timing_checks.json': sha(output/'timing_checks.json')}, videos=32, nominal_targets_checked=35524,
         actual_cache_time_arrays_checked=False, feature_arrays_combined=False,
         full_native_publication_required_before_derivation=True, detector_benchmark_run=False, paid_calls=0,
         scope='Count-derived nominal grids only;future derivation must check actual cached time arrays,source hashes and full publications. Not exact video PTS or physical motion alignment.'))
    print(json.dumps(dict(status='passed_count_derived_timing_math_only', videos=32, nominal_targets=35524)), flush=True)


if __name__ == '__main__':main()
