"""Frozen W42 controls and committed, independently sampled occupancy-score archive."""
from collections import Counter
import gzip
import itertools
import json
import numpy as np
from search import HERE, sha, config_id
from border_change_model import FrozenJointControls
from occupancy_motif_scores import mix_supported


def condition(spec):
    return spec['view']+'/'+spec['order'] if spec['family'] == 'occupancy_motif' else spec['family']


def configurations(cfg):
    result = {}
    def add(spec):
        ident = config_id(spec);assert ident not in result;result[ident] = spec
    for objective in cfg['base_objectives']:
        add(dict(family='frozen_joint75', base_objective=objective))
    grid = list(itertools.product(cfg['floors'], cfg['spacing_s'], cfg['cap_per_min']))
    for objective, (floor, spacing, cap) in itertools.product(cfg['base_objectives'], grid):
        add(dict(family='regrid_joint75', base_objective=objective,
                 score_floor=floor, spacing_s=spacing, cap_per_min=cap))
    mixtures = list(itertools.product(cfg['base_objectives'], cfg['motif_weights']))+[(None, 1.)]
    for view, order, window, (objective, weight), (floor, spacing, cap) in itertools.product(
            cfg['views'], cfg['orders'], cfg['motif_windows_s'], mixtures, grid):
        add(dict(family='occupancy_motif', view=view, order=order, motif_window_s=window,
                 base_objective=objective, motif_weight=weight,
                 score_floor=floor, spacing_s=spacing, cap_per_min=cap))
    counts = Counter(condition(s) for s in result.values())
    assert len(result) == cfg['expected_configurations'] == 2066
    assert counts['frozen_joint75'] == 2 and counts['regrid_joint75'] == 48
    assert all(counts[v+'/'+o] == 336 for v, o in itertools.product(cfg['views'], cfg['orders']))
    return result


class SavedOccupancyMotifs(FrozenJointControls):
    def __init__(self, archive, cfg):
        super().__init__(archive, cfg)
        folder = HERE/'diagnostics'/cfg['occupancy_score_preflight']
        preflight = json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
        assert preflight['status'] == 'passed' and not preflight['completed_detector_benchmark']
        assert preflight['native_curves'] == 1536 and preflight['independently_checked_native_samples'] == 4608
        assert all(sha(HERE/n) == h for n, h in preflight['source_hashes'].items())
        assert all(sha(folder/n) == h for n, h in preflight['outputs'].items())
        assert preflight['score_archive'] == archive.receipt
        assert preflight['old_controls'] == self.receipt
        # Check cache/descriptor metadata provenance as well as the score bytes.
        descriptor_folder = HERE/'diagnostics/20261020_occupancy_motifs_v3'
        assert preflight['model_inputs']['preflight_sha256'] == sha(descriptor_folder/'receipt.json')
        assert all(sha(descriptor_folder/n) == h for n, h in preflight['model_inputs']['input_hashes'].items())
        self.cues = {};native_values = 0
        with gzip.open(folder/'native_scores.jsonl.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                key = row['outer_fold'], row['video_id'], row['view'], row['order'], row['half_window_s']
                assert key not in self.cues
                cue = np.asarray(row['candidate_scores'], np.float64)
                supported = np.asarray(row['supported_candidates'], bool)
                assert cue.shape == supported.shape == archive.anchors[key[:2]].shape
                assert np.isfinite(cue).all() and np.all((cue >= 0) & (cue <= 1))
                assert not cue[~supported].any()
                self.cues[key] = cue, supported;native_values += len(row['native_scores'])
        expected = set(itertools.product(range(4), sorted(archive.protocol['fold_by_video']),
                                        cfg['views'], cfg['orders'], cfg['motif_windows_s']))
        assert set(self.cues) == expected and native_values == preflight['native_score_values']
        self.receipt = dict(**self.receipt, motif_score_preflight=folder.name,
            motif_preflight_sha256=sha(folder/'receipt.json'), motif_output_hashes=preflight['outputs'],
            cached_motif_curves=len(self.cues), motif_native_values=native_values,
            scope='Committed fixed fold-excluded occupancy motif scores. Native distance samples checked at4608 points;all interpolation/mixing checked. No new descriptor/nearest-distance computation,model inference,query labels or paid calls in benchmark adapter.')

    def score(self, fold, vid, spec):
        if spec['family'] in ['frozen_joint75', 'regrid_joint75']:
            return super().score(fold, vid, spec)
        cue, supported = self.cues[fold, vid, spec['view'], spec['order'], spec['motif_window_s']]
        base = None if spec['base_objective'] is None else self.old.score(fold, vid, self.frozen[fold, spec['base_objective']])
        return mix_supported(base, cue, supported, spec['motif_weight'])
