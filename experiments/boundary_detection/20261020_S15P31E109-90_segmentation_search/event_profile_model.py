"""Replay committed joint75 score curves;candidate-rule grid keeps old IDs."""
import gzip
import itertools
import json
import subprocess
import numpy as np
from search import HERE, ROOT, sha, config_id
from event_candidate_rules import RULES


def rule_for_config(spec):
    return None if spec['family'] == 'inherited' else spec.get('candidate_rule', 'all')


def configurations(cfg):
    assert cfg['event_candidate_rules'] == RULES and cfg['representations'] == ['joint75']
    result = {}
    for run, objective in itertools.product(cfg['control_runs'], ['boundary_f1', 'interval_iou']):
        spec = dict(family='inherited', source_run=run, source_objective=objective); result[config_id(spec)] = spec
    choices = [('profile_only', None, 1.)]+[('hybrid_'+p, p, w) for p, w in itertools.product(['boundary_f1', 'interval_iou'], cfg['hybrid_profile_weights'])]
    for choice, window, mode, floor, spacing, cap, rule in itertools.product(choices, cfg['profile_windows_s'], cfg['negative_modes'], cfg['floors'], cfg['spacing_s'], cfg['cap_per_min'], RULES):
        family, policy, weight = choice
        spec = dict(family=family, base_policy=policy, profile_weight=weight, representation='joint75',
            profile_window_s=window, negative_mode=mode, score_floor=floor, spacing_s=spacing, cap_per_min=cap)
        if rule != 'all': spec['candidate_rule'] = rule
        ident = config_id(spec); assert ident not in result; result[ident] = spec
    assert len(result) == cfg['expected_configurations'] == 4036
    return result


class SavedJointProfiles:
    def __init__(self, archive, cfg):
        self.archive = archive; self.curves = {}; self.times = {}
        folder = HERE/'runs'/cfg['joint_endpoint_curve_source_run']
        protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        assert json.loads((folder/'publication_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        assert protocol['inputs'] == archive.protocol['inputs'] and protocol['fold_by_video'] == archive.protocol['fold_by_video']
        self.bank_records = json.loads((folder/'activity_exemplar_banks.json').read_text(encoding='utf-8'))
        self.banks = {(r['outer_fold'], r['video_id'], r['profile_window_s'], r['negative_mode']): r for r in self.bank_records}
        self.reference_records = json.loads((folder/'reference_pools.json').read_text(encoding='utf-8'))
        self.references = {(r['outer_fold'], r['query_video']): r['reference_videos'] for r in self.reference_records}
        assert self.bank_records == json.loads((archive.folder/'activity_exemplar_banks.json').read_text(encoding='utf-8'))
        assert self.reference_records == json.loads((archive.folder/'reference_pools.json').read_text(encoding='utf-8'))
        path = folder/'directed_score_curves.jsonl.gz'; relative = path.relative_to(ROOT).as_posix()
        blob = subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT, text=True).strip()
        assert blob == subprocess.check_output(['git', 'hash-object', '--no-filters', relative], cwd=ROOT, text=True).strip()
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                if row['representation'] != 'joint75': continue
                key = row['outer_fold'], row['video_id'], 'joint75', row['profile_window_s'], row['negative_mode']
                assert key not in self.curves
                native, candidate = np.asarray(row['native_scores']), np.asarray(row['candidate_scores'])
                vid = row['video_id']; times = np.arange(len(native))/4
                if vid in self.times: np.testing.assert_array_equal(self.times[vid], times)
                else: self.times[vid] = times
                assert np.isfinite(native).all() and np.all((native >= 0) & (native <= 1))
                np.testing.assert_allclose(candidate, np.interp(archive.anchors[row['outer_fold'], vid], times, native), atol=1e-12, rtol=0)
                self.curves[key] = dict(native=native, candidate=candidate, neutral_frames=row['neutral_frames'])
        assert len(self.curves) == 512 and len(self.times) == 32 and len(self.banks) == 512 and len(self.references) == 128
        self.receipt = dict(source_run=folder.name, source_git_blob=blob,
            source_hashes={n: sha(folder/n) for n in ['protocol.json', 'publication_validation.json', 'activity_exemplar_banks.json', 'reference_pools.json', 'directed_score_curves.jsonl.gz']},
            cached_curves=512, native_fps=4, representation='joint75',
            scope='Exact committed native/candidate joint75 curves only;historical frozen activity/content exemplars. No NPZ feature loading,nearest-distance recomputation,new encoder,training or paid calls.')

    def query(self, fold, vid, rep, window, mode):
        assert rep == 'joint75'
        return self.curves[fold, vid, rep, window, mode]

    def score(self, fold, vid, spec):
        score = self.query(fold, vid, spec['representation'], spec['profile_window_s'], spec['negative_mode'])['candidate']
        policy, weight = spec['base_policy'], spec['profile_weight']
        return score if policy is None else (1-weight)*self.archive.base[fold, vid, policy]+weight*score
