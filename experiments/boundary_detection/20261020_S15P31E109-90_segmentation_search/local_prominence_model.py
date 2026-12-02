"""Frozen W60 score reuse plus label-free elapsed-time prominence transforms."""
import gzip
import itertools
import json
import numpy as np
from search import HERE, sha
from multiscale_fusion_saved_model import SavedMultiscaleFusionBoundaries
from local_score_prominence import local_score_prominence
from query_calibration import time_rank


class LocalProminenceBoundaries:
    def __init__(self, archive, cfg):
        self.archive, self.cfg = archive, cfg
        folder = HERE/'runs'/cfg['source_run']
        publication = json.loads((folder/'publication_validation.json').read_text(encoding='utf-8'))
        assert publication['status'] == 'passed'
        names = ['protocol.json', 'selected_by_fold.json', 'crossfit_per_video_scores.csv', 'predictions.jsonl.gz',
                 'multiscale_fusion_curves.jsonl.gz', 'multiscale_fusion_curve_validation.json',
                 'multiscale_fusion_prediction_validation.json', 'selection_consistency_validation.json']
        hashes = {n: sha(folder/n) for n in names}
        assert all(publication['artifact_hashes'][n] == h for n, h in hashes.items())
        protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        assert protocol['inputs'] == archive.protocol['inputs'] and protocol['fold_by_video'] == archive.protocol['fold_by_video']
        self.saved = SavedMultiscaleFusionBoundaries(archive, protocol['config'], folder)
        selected = json.loads((folder/'selected_by_fold.json').read_text(encoding='utf-8'))
        self.controls = {(r['fold'], r['objective']): r['configuration'] for r in selected}
        selected_ids = {(r['fold'], r['objective']): r['config_id'] for r in selected}
        assert len(self.controls) == len(selected_ids) == 8
        pairs = [(o, item['id']) for item, o in itertools.product(protocol['inputs'], cfg['base_objectives'])]
        wanted = {(selected_ids[protocol['fold_by_video'][v], o], v) for o, v in pairs}
        found = {}
        with gzip.open(folder/'predictions.jsonl.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                key = row['config_id'], row['video_id']
                if key in wanted:
                    assert key not in found
                    found[key] = np.asarray(row['times_s'], dtype=float)
        assert set(found) == wanted
        self.expected = {(o, v): found[selected_ids[protocol['fold_by_video'][v], o], v] for o, v in pairs}
        assert len(self.expected) == 64
        self.durations = {item['id']: item['duration_s'] for item in protocol['inputs']}
        self.transformed, self.base_cache, self.score_cache = {}, {}, {}
        preparations = {}
        for field, status in [('synthetic_preparation', 'passed_mathematical_preparation_only'),
                              ('real_preparation', 'passed_real_saved_score_pilot_preparation_only')]:
            path = HERE/'diagnostics'/cfg[field]/'receipt.json'
            proof = json.loads(path.read_text(encoding='utf-8'))
            assert proof['status'] == status and not proof['detector_benchmark'] and proof['paid_calls'] == 0
            assert all(sha(HERE/n) == h for n, h in proof['source_hashes'].items())
            assert all(sha(path.parent/n) == h for n, h in proof['output_hashes'].items())
            preparations[field] = sha(path)
        self.receipt = dict(source_run=cfg['source_run'], source_publication_sha256=sha(folder/'publication_validation.json'),
                            source_hashes=hashes, frozen_score_inputs=self.saved.receipt, preparation_receipt_hashes=preparations,
                            scope='Published W60 pure fusion cues and its two selected automatic policies. Only64selected controls replayed,not the whole old10604configuration grid. No query GT/count/density,new encoder/head/API.')

    def resolved(self, fold, spec):
        if spec['family'] == 'frozen_wave60':
            return self.saved.resolved(fold, self.controls[fold, spec['base_objective']])
        return spec

    def base(self, fold, vid, objective):
        key = fold, vid, objective
        if key not in self.base_cache:
            self.base_cache[key] = self.saved.score(fold, vid, self.controls[fold, objective])
        return self.base_cache[key]

    def cue(self, fold, vid, raw, form, operator, pm, nm, method):
        key = fold, vid, raw, form, operator, pm, nm
        values = self.saved.fused[key]
        if method == 'raw':
            return values
        full_key = key+(method,)
        if full_key not in self.transformed:
            anchors = self.archive.anchors[fold, vid]
            if method == 'rank5':
                score = time_rank(anchors, values, 'local10')
            else:
                assert method in ['prominence2', 'prominence5', 'prominence10']
                score = local_score_prominence(anchors, values, self.durations[vid], float(method.removeprefix('prominence')), self.cfg['minimum_scale'])[0]
            self.transformed[full_key] = score
        return self.transformed[full_key]

    def prepare_fold(self, fold, items):
        self.score_cache.clear()
        for item, raw, form, operator, pm, nm, method in itertools.product(items, self.cfg['raw_views'], self.cfg['forms'],
                self.cfg['operators'], self.cfg['positive_modes'], self.cfg['negative_modes'], self.cfg['methods']):
            self.cue(fold, item['id'], raw, form, operator, pm, nm, method)

    def score(self, fold, vid, spec):
        if spec['family'] in ['frozen_wave60', 'regrid_wave60']:
            return self.base(fold, vid, spec['base_objective'])
        assert spec['family'] == 'local_prominence'
        key = (fold, vid)+tuple(spec[k] for k in ['raw_view', 'form', 'operator', 'positive_mode', 'negative_mode', 'method', 'base_objective'])
        if key not in self.score_cache:
            cue = self.cue(fold, vid, *key[2:8])
            if spec['base_objective'] is None:
                assert spec['cue_weight'] == 1
                values = cue
            else:
                assert spec['cue_weight'] == .5
                values = .5*self.base(fold, vid, spec['base_objective'])+.5*cue
            self.score_cache[key] = values
        return self.score_cache[key]
