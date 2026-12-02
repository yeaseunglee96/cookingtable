"""Matched-budget and scalar legacy-rank preparation; no actual detector metrics."""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump
from local_prominence_grid import configurations, condition
from local_prominence_reference import scalar_rank5
from query_calibration import time_rank
from multiscale_fusion_sources import source_names


def main():
    target = HERE/'pipeline_receipts/20261021_local_prominence_grid_v1.json'
    assert not target.exists()
    names = source_names('probe_local_prominence_grid.py', 'config_local_prominence_search.json', 'LOCAL_PROMINENCE_SEARCH_PROTOCOL.md')
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    cfg = json.loads((HERE/'config_local_prominence_search.json').read_text(encoding='utf-8'))
    configs = configurations(cfg)
    signatures = {}
    for method in cfg['methods']:
        signatures[method] = {json.dumps({k: v for k, v in spec.items() if k != 'method'}, sort_keys=True)
                              for spec in configs.values() if spec.get('method') == method}
    assert all(v == signatures['raw'] and len(v) == 1944 for v in signatures.values())
    rejected = 0
    for field, value in [('cue_weights', [.25]), ('new_policy_cap', 6), ('floors', [.5, .5, .65])]:
        bad = copy.deepcopy(cfg)
        bad[field] = value
        try:
            configurations(bad)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError('Invalid grid accepted')
    rng = np.random.default_rng(90)
    max_error = 0.
    for n in [2, 3, 9, 25, 61]:
        for iteration in range(20):
            times = np.sort(rng.choice(np.arange(1, 501)/8, n, replace=False))
            values = rng.uniform(.1, .9, n) if iteration % 2 else rng.choice([.2, .5, .8], n)
            actual, expected = time_rank(times, values, 'local10'), scalar_rank5(times, values)
            error = float(np.max(np.abs(actual-expected)))
            assert error == 0
            max_error = max(max_error, error)
    dump(target, dict(status='passed_grid_preparation_only', configurations=len(configs), method_counts=dict(Counter(condition(s) for s in configs.values())),
         matched_method_signatures=1944, invalid_grids_rejected=rejected, scalar_legacy_rank_arrays_checked=100,
         maximum_rank_error=max_error, source_hashes={n: sha(HERE/n) for n in names},
         configurations_sha256=hashlib.sha256(json.dumps(configs, sort_keys=True).encode()).hexdigest(),
         detector_benchmark=False, detector_metrics_computed=False, paid_calls=0))
    print(json.dumps(dict(status='passed_grid_preparation_only', configurations=len(configs), matched_settings_per_method=1944, rank_arrays=100)), flush=True)


if __name__ == '__main__':
    main()
