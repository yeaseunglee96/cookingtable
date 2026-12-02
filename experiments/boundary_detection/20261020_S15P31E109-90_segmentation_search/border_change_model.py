"""Gated border-change cache adapter and frozen-fold joint75 score mixtures."""
from collections import Counter
import gzip
import hashlib
import itertools
import json
import numpy as np
from search import HERE, ROOT, config_id, sha
from border_change_scores import change_scores, VIEWS, NORMALIZATIONS
from event_profile_model import SavedJointProfiles


def condition(spec):
    if spec['family'] == 'border_change':
        return spec['view']+'/'+spec['normalization']
    return spec['family']


def configurations(cfg):
    assert cfg['views'] == VIEWS and cfg['normalizations'] == NORMALIZATIONS
    result = {}

    def add(spec):
        ident = config_id(spec)
        assert ident not in result
        result[ident] = spec

    for objective in cfg['base_objectives']:
        add(dict(family='frozen_joint75', base_objective=objective))
    grid = list(itertools.product(cfg['floors'], cfg['spacing_s'], cfg['cap_per_min']))
    for objective, (floor, spacing, cap) in itertools.product(cfg['base_objectives'], grid):
        add(dict(family='regrid_joint75', base_objective=objective,
                 score_floor=floor, spacing_s=spacing, cap_per_min=cap))
    choices = [(o, w) for o, w in itertools.product(cfg['base_objectives'], cfg['border_weights'])]
    choices.append((None, 1.))  # Pure new cue is included once, not once per base.
    for view, normalization, window, (objective, weight), (floor, spacing, cap) in itertools.product(
            cfg['views'], cfg['normalizations'], cfg['border_windows_s'], choices, grid):
        add(dict(family='border_change', view=view, normalization=normalization,
                 border_window_s=window, base_objective=objective, border_weight=weight,
                 score_floor=floor, spacing_s=spacing, cap_per_min=cap))
    assert len(result) == cfg['expected_configurations'] == 2066
    counts = Counter(condition(spec) for spec in result.values())
    assert counts['frozen_joint75'] == 2 and counts['regrid_joint75'] == 48
    assert all(counts[v+'/'+n] == 336 for v, n in itertools.product(VIEWS, NORMALIZATIONS))
    return result


def mixture(base, cue, weight):
    cue = np.asarray(cue, np.float64)
    assert cue.ndim == 1 and np.isfinite(cue).all() and np.all((cue >= 0) & (cue <= 1))
    assert np.isfinite(weight) and 0 <= weight <= 1
    if base is None:
        assert weight == 1
        return cue.copy()
    base = np.asarray(base, np.float64)
    assert base.shape == cue.shape and np.isfinite(base).all() and np.all((base >= 0) & (base <= 1))
    return (1-weight)*base+weight*cue


class FrozenJointControls:
    """Existing data only; independent of the unfinished new feature cache."""
    def __init__(self, archive, cfg):
        self.archive = archive
        media = archive.protocol['inputs']
        self.old = SavedJointProfiles(archive, cfg)
        old_folder = HERE/'runs'/cfg['frozen_policy_run']
        old_protocol = json.loads((old_folder/'protocol.json').read_text(encoding='utf-8'))
        assert old_protocol['inputs'] == archive.protocol['inputs']
        assert old_protocol['fold_by_video'] == archive.protocol['fold_by_video']
        assert json.loads((old_folder/'validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        assert json.loads((HERE/'runs'/cfg['joint_endpoint_curve_source_run']/'publication_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        chosen = json.loads((old_folder/'selected_by_fold.json').read_text(encoding='utf-8'))
        self.frozen = {(r['fold'], r['objective']): r['configuration'] for r in chosen}
        assert len(self.frozen) == 8 and all(r['representation'] == 'joint75' for r in self.frozen.values())
        selected_ids = {(r['fold'], r['objective']): r['config_id'] for r in chosen}
        wanted = {(selected_ids[archive.protocol['fold_by_video'][r['id']], o], r['id'])
                  for r, o in itertools.product(media, cfg['base_objectives'])}
        found = {}
        with gzip.open(old_folder/'predictions.jsonl.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                r = json.loads(line);key = r['config_id'], r['video_id']
                if key in wanted:
                    assert key not in found
                    found[key] = np.asarray(r['times_s'], np.float64)
        assert set(found) == wanted
        self.expected = {(o, r['id']): found[selected_ids[archive.protocol['fold_by_video'][r['id']], o], r['id']]
                         for r, o in itertools.product(media, cfg['base_objectives'])}
        self.receipt = dict(old_curves=self.old.receipt, frozen_policy_run=cfg['frozen_policy_run'],
            frozen_source_hashes={n: sha(old_folder/n) for n in ['protocol.json', 'validation.json', 'selected_by_fold.json', 'predictions.jsonl.gz']})

    def resolved(self, fold, spec):
        if spec['family'] == 'frozen_joint75':
            return self.frozen[fold, spec['base_objective']].copy()
        return spec

    def score(self, fold, vid, spec):
        assert spec['family'] in ['frozen_joint75', 'regrid_joint75']
        return self.old.score(fold, vid, self.frozen[fold, spec['base_objective']])


class BorderChanges(FrozenJointControls):
    def __init__(self, archive, cfg):
        self.archive = archive
        folder = HERE/'feature_sets'/cfg['feature_set']
        review_folder = HERE/'diagnostics'/cfg['visual_review']
        # Deliberately closed until independent numerical AND actual visual review.
        paths = [folder/'validation.json', folder/'independent_validation.json',
                 review_folder/'receipt.json', review_folder/'review_complete.json']
        assert all(p.exists() for p in paths), 'Feature audit and recorded frame review required before score derivation'
        validation, audit, visual, reviewed = [json.loads(p.read_text(encoding='utf-8')) for p in paths]
        assert validation['status'] == audit['status'] == reviewed['status'] == 'passed'
        assert visual['status'] == 'passed_pending_visual_inspection'
        assert reviewed['receipt_sha256'] == sha(paths[2])
        assert len(visual['rows']) == len(reviewed['sheets']) == 3
        assert {r['sheet']: r['sha256'] for r in visual['rows']} == reviewed['sheets']
        assert all(sha(ROOT/n) == h for n, h in reviewed['sheets'].items())
        assert audit['input_hashes']['validation.json'] == sha(paths[0])
        assert audit['input_hashes']['receipts.json'] == sha(folder/'receipts.json')
        assert audit['input_hashes']['protocol.json'] == sha(folder/'protocol.json')
        protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        media = [{k: r[k] for k in ['id', 'video', 'video_sha256', 'duration_s']} for r in archive.protocol['inputs']]
        assert protocol['inputs'] == media and protocol['config']['fps'] == 4
        receipts = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
        self.native = {};self.candidates = {};total = 0
        for item in media:
            row = receipts[item['id']];path = ROOT/row['source']
            assert sha(path) == row['sha256'] and sha(ROOT/item['video']) == item['video_sha256']
            with np.load(path) as data:
                arrays = {k: data[k] for k in ['times', 'occupancy', 'frame_sha256']}
            assert all(hashlib.sha256(a.tobytes()).hexdigest() == row['arrays_sha256'][k] for k, a in arrays.items())
            np.testing.assert_array_equal(arrays['times'], np.arange(row['samples'])/4)
            assert arrays['occupancy'].shape == (row['samples'], 12)
            for window, normalization in itertools.product(cfg['border_windows_s'], cfg['normalizations']):
                self.native[item['id'], window, normalization] = change_scores(arrays['occupancy'], 4, window, normalization)
            total += row['samples']
        assert len(media) == 32 and total == audit['all_frame_hashes_replayed'] == validation['new_decoded_frames']
        super().__init__(archive, cfg)
        frozen_receipt = self.receipt
        self.receipt = dict(**frozen_receipt, feature_set=folder.name, feature_samples=total,
            feature_input_hashes={p.name: sha(p) for p in paths[:2]},
            feature_protocol_sha256=sha(folder/'protocol.json'), feature_receipts_sha256=sha(folder/'receipts.json'),
            visual_input_hashes={p.name: sha(p) for p in paths[2:]},
            native_curve_tables=len(self.native), new_model_forwards=0, paid_calls=0,
            scope='Audited numerical occupancy changes;frozen W42 fold policies and committed old curves. Query labels/counts never enter new score calculation. Whole-video q95 is offline unlabeled normalization. Same development-exposed cohort,not independent final confirmation.')

    def resolved(self, fold, spec):
        if spec['family'] == 'frozen_joint75':
            return self.frozen[fold, spec['base_objective']].copy()
        return spec

    def score(self, fold, vid, spec):
        if spec['family'] in ['frozen_joint75', 'regrid_joint75']:
            return super().score(fold, vid, spec)
        key = fold, vid, spec['view'], spec['normalization'], spec['border_window_s']
        if key not in self.candidates:
            curve = self.native[vid, spec['border_window_s'], spec['normalization']]
            self.candidates[key] = np.interp(self.archive.anchors[fold, vid], curve['times'], curve['scores'][spec['view']])
        base = None if spec['base_objective'] is None else self.old.score(fold, vid, self.frozen[fold, spec['base_objective']])
        return mixture(base, self.candidates[key], spec['border_weight'])
