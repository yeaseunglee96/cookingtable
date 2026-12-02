"""Matched raw/rank/prominence search budgets with exact W60 selected controls."""
from collections import Counter
import itertools
from search import config_id


def condition(spec):
    if spec['family'] == 'local_prominence':
        return spec['method']
    return spec['family']


def configurations(cfg):
    assert cfg['methods'] == ['raw', 'rank5', 'prominence2', 'prominence5', 'prominence10']
    assert cfg['minimum_scale'] == .025 and cfg['cue_weights'] == [.5]
    assert cfg['new_policy_cap'] is None
    result = {}

    def add(spec):
        ident = config_id(spec)
        assert ident not in result
        result[ident] = spec

    for objective in cfg['base_objectives']:
        add(dict(family='frozen_wave60', base_objective=objective))
        for floor, spacing in itertools.product(cfg['floors'], cfg['spacing_s']):
            add(dict(family='regrid_wave60', base_objective=objective, score_floor=floor, spacing_s=spacing, cap_per_min=None))
    choices = [(None, 1.)]+[(o, .5) for o in cfg['base_objectives']]
    for raw, form, operator, pm, nm, method, (objective, weight), floor, spacing in itertools.product(
            cfg['raw_views'], cfg['forms'], cfg['operators'], cfg['positive_modes'], cfg['negative_modes'],
            cfg['methods'], choices, cfg['floors'], cfg['spacing_s']):
        add(dict(family='local_prominence', raw_view=raw, form=form, operator=operator, positive_mode=pm,
                 negative_mode=nm, method=method, base_objective=objective, cue_weight=weight,
                 score_floor=floor, spacing_s=spacing, cap_per_min=None))
    counts = Counter(condition(s) for s in result.values())
    assert len(result) == cfg['expected_configurations'] == 9740
    assert counts == Counter(dict(frozen_wave60=2, regrid_wave60=18, **{m: 1944 for m in cfg['methods']}))
    return result
