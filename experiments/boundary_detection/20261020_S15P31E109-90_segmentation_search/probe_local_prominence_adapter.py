"""Actual W60selected replay and four heldout panels before W61 search."""
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from local_prominence_model import LocalProminenceBoundaries
from local_prominence_grid import configurations
from local_prominence_reference import independent_transform
from multiscale_fusion_sources import source_names
from relative_context import select_positive_candidates
from verify_calibrated_selection import optimum


def sources():
    return source_names('probe_local_prominence_adapter.py', 'local_prominence_model.py', 'config_local_prominence_search.json',
                        'LOCAL_PROMINENCE_SEARCH_PROTOCOL.md', 'LOCAL_SCORE_PROMINENCE_PROTOCOL.md', 'LOCAL_SCORE_PROMINENCE_REAL_PROTOCOL.md')


def main():
    out = HERE/'diagnostics/20261021_local_prominence_adapter_v1'
    assert not out.exists()
    names = sources()
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    hashes = {n: sha(HERE/n) for n in names}
    cfgpath = HERE/'config_local_prominence_search.json'
    cfg = json.loads(cfgpath.read_text(encoding='utf-8'))
    grid = HERE/'pipeline_receipts/20261021_local_prominence_grid_v1.json'
    guard = json.loads(grid.read_text(encoding='utf-8'))
    assert guard['status'] == 'passed_grid_preparation_only' and len(configurations(cfg)) == 9740
    assert all(sha(HERE/n) == h for n, h in guard['source_hashes'].items())
    archive = QueryScoreArchive(cfg['score_archive_run'])
    model = LocalProminenceBoundaries(archive, cfg)
    items = {x['id']: x for x in archive.protocol['inputs']}
    folds = archive.protocol['fold_by_video']
    controls = 0
    for vid, objective in itertools.product(items, cfg['base_objectives']):
        fold = folds[vid]
        spec = dict(family='frozen_wave60', base_objective=objective)
        resolved = model.resolved(fold, spec)
        cap = None if resolved['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*resolved['cap_per_min'])
        pred = select_positive_candidates(archive.anchors[fold, vid], model.score(fold, vid, spec), resolved['spacing_s'], resolved['score_floor'], cap)
        np.testing.assert_array_equal(pred, model.expected[objective, vid])
        controls += 1
    rows = []
    transforms = mixtures = optima = 0
    transform_error = mixture_error = gap = 0.
    choices = [(None, 1.)]+[(o, .5) for o in cfg['base_objectives']]
    for fold in range(4):
        vid = min((v for v in items if folds[v] == fold), key=lambda v: (len(archive.anchors[fold, v]), v))
        times = archive.anchors[fold, vid]
        for raw, form, operator, pm, nm, method in itertools.product(cfg['raw_views'], cfg['forms'], cfg['operators'], cfg['positive_modes'], cfg['negative_modes'], cfg['methods']):
            original = model.saved.fused[fold, vid, raw, form, operator, pm, nm]
            expected = independent_transform(times, original, items[vid]['duration_s'], method)
            actual = model.cue(fold, vid, raw, form, operator, pm, nm, method)
            error = float(np.max(np.abs(actual-expected)))
            assert error <= (0 if method in ['raw', 'rank5'] else 1e-12)
            transforms += 1
            transform_error = max(transform_error, error)
            for objective, weight in choices:
                spec = dict(family='local_prominence', raw_view=raw, form=form, operator=operator, positive_mode=pm, negative_mode=nm,
                            method=method, base_objective=objective, cue_weight=weight, score_floor=.5, spacing_s=1., cap_per_min=None)
                values = model.score(fold, vid, spec)
                reference = expected if objective is None else np.asarray([.5*float(a)+.5*float(z) for a, z in zip(model.base(fold, vid, objective), expected)])
                error_mix = float(np.max(np.abs(values-reference)))
                assert error_mix <= 1e-12
                mixture_error = max(mixture_error, error_mix)
                pred = select_positive_candidates(times, values, 1., .5, None)
                utility = values-.5
                delta = abs(float(utility[np.searchsorted(times, pred)].sum())-optimum(times, utility, 1., None))
                assert delta <= 1e-9
                gap = max(gap, delta)
                mixtures += 1
                optima += 1
            rows.append(dict(fold=fold, video_id=vid, raw_view=raw, form=form, operator=operator, positive_mode=pm, negative_mode=nm,
                             method=method, anchors=len(times), maximum_transform_error=error,
                             score_sha256=hashlib.sha256(np.asarray(actual, dtype='<f8').tobytes()).hexdigest()))
    assert controls == 64 and transforms == 1440 and mixtures == optima == 4320
    assert all(sha(HERE/n) == h for n, h in hashes.items())
    out.mkdir()
    dump(out/'pilot_checks.json', rows)
    dump(out/'receipt.json', dict(status='passed_adapter_preparation_only',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), source_hashes=hashes,
         config_sha256=sha(cfgpath), grid_receipt_sha256=sha(grid), inputs=model.receipt, selected_control_arrays_exact=64,
         full_candidate_transforms_checked=transforms, fixed_mixture_arrays_checked=mixtures, independent_decoder_optima_checked=optima,
         maximum_transform_error=transform_error, maximum_mixture_error=mixture_error, maximum_decoder_utility_gap=gap,
         pilot_checks_sha256=sha(out/'pilot_checks.json'), detector_metrics_computed=False, paid_calls=0,
         scope='Four label-blind minimum-anchor actual-heldout queries;all72cue sources/five methods/three fixed blends at1s spacing and0.5floor.64W60selected timestamps exact,not a full old-grid replay or GT accuracy check.'))
    print(json.dumps(dict(status='passed_adapter_preparation_only', controls=controls, transforms=transforms, mixtures=mixtures, optima=optima)), flush=True)


if __name__ == '__main__':
    main()
