"""Check the new adapter's old-only branch; never read new feature arrays."""
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from border_change_model import FrozenJointControls, configurations, mixture
from relative_context import select_positive_candidates


def main():
    target = HERE/'diagnostics/20261020_border_frozen_controls_v1'
    target.mkdir(exist_ok=False)
    start = time.perf_counter()
    cfg = json.loads((HERE/'config_border_change.json').read_text(encoding='utf-8'))
    sources = {n: sha(HERE/n) for n in ['probe_frozen_border_controls.py', 'border_change_model.py',
        'config_border_change.json', 'event_profile_model.py', 'query_score_archive.py', 'relative_context.py',
        'proposal_context.py', 'search.py']}
    protocol = dict(execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes=sources, scope='Existing frozen joint75 branch only. No occupancy cache read,new score curves,new boundaries or new benchmark metrics.',
        new_model_forwards=0, paid_calls=0)
    dump(target/'protocol.json', protocol)
    archive = QueryScoreArchive(cfg['score_archive_run'])
    controls = FrozenJointControls(archive, cfg)
    specs = configurations(cfg)
    regrid = [s for s in specs.values() if s['family'] == 'regrid_joint75']
    operating_points = []
    for (fold, objective), spec in controls.frozen.items():
        point = dict(family='regrid_joint75', base_objective=objective,
            **{k: spec[k] for k in ['score_floor', 'spacing_s', 'cap_per_min']})
        assert point in regrid
        operating_points.append(dict(fold=fold, objective=objective, configuration=point))
    items = archive.protocol['inputs'];assert len(items) == 32
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items)
    maximum = 0.;minimum = 1.;largest = 0.;arrays = 0;selected = []
    for fold in range(4):
        for item in items:
            vid = item['id'];anchors = archive.anchors[fold, vid]
            for objective in cfg['base_objectives']:
                spec = dict(family='frozen_joint75', base_objective=objective)
                resolved = controls.resolved(fold, spec)
                score = controls.score(fold, vid, spec)
                source = controls.old.query(fold, vid, 'joint75', resolved['profile_window_s'], resolved['negative_mode'])['candidate']
                weight = resolved['profile_weight']
                if resolved['base_policy'] is None:
                    direct = source.copy()
                else:
                    base = archive.base[fold, vid, resolved['base_policy']]
                    direct = np.array([math.fsum([(1-weight)*float(a), weight*float(b)]) for a, b in zip(base, source)])
                error = float(np.max(abs(score-direct)))
                assert error <= 1e-12
                maximum = max(maximum, error);minimum = min(minimum, float(score.min()));largest = max(largest, float(score.max()));arrays += 1
                # Exercise the exact bound contract used by later convex mixtures.
                mixture(score, np.zeros_like(score), .25)
                if archive.protocol['fold_by_video'][vid] != fold:
                    continue
                cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                prediction = select_positive_candidates(anchors, score, resolved['spacing_s'], resolved['score_floor'], cap)
                np.testing.assert_array_equal(prediction, controls.expected[objective, vid])
                point = next(p['configuration'] for p in operating_points if p['fold'] == fold and p['objective'] == objective)
                replay = select_positive_candidates(anchors, controls.score(fold, vid, point), point['spacing_s'], point['score_floor'], cap)
                np.testing.assert_array_equal(replay, prediction)
                selected.append(dict(video_id=vid, objective=objective, fold=fold, boundaries=len(prediction),
                    frozen_exact=True, regrid_original_operating_point_exact=True))
    assert arrays == 256 and len(selected) == 64
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items)
    assert all(sha(HERE/n) == h for n, h in sources.items())
    old_folder = HERE/'runs'/cfg['frozen_policy_run']
    assert all(sha(old_folder/n) == h for n, h in controls.receipt['frozen_source_hashes'].items())
    result = dict(status='passed', videos=32, fold_query_score_arrays=arrays, maximum_scalar_score_error=maximum,
        minimum_score=minimum, maximum_score=largest, selected_arrays_exact=64,
        regrid_operating_points=operating_points, selected_checks=selected, old_sources=controls.receipt,
        source_hashes=sources, elapsed_seconds=time.perf_counter()-start, new_feature_cache_read=False,
        new_cohort_scores_computed=False, new_boundaries_proposed=False, detector_benchmark_complete=False,
        new_model_forwards=0, paid_calls=0)
    dump(target/'receipt.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ['selected_checks', 'old_sources', 'source_hashes', 'regrid_operating_points']}), flush=True)


if __name__ == '__main__':
    main()
