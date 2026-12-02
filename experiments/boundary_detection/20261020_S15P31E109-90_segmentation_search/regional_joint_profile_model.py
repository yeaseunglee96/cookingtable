"""Joint activity/regional content before neighbor selection, fixed weight .75."""
import gzip
import itertools
import json
import subprocess
import numpy as np
from search import HERE, ROOT, sha
from local_profile_model import LocalProfiles, configurations
from joint_profile_model import joint_vectors, weighted_neighbors


class RegionalJointProfiles(LocalProfiles):
    def __init__(self, archive, cfg):
        parent = dict(cfg, representations=['legacy4', 'fixed4', 'assignment4', 'center4', 'top4', 'contrast4'])
        super().__init__(archive, parent)
        self.sources = cfg['regional_joint_content_sources']
        assert self.sources == {'joint75': 'assignment4', 'center75': 'center4', 'top75': 'top4', 'contrast75': 'contrast4'}
        assert cfg['regional_joint_content_weight'] == .75
        self.weights = {name: .75 for name in self.sources}
        for vid, window in itertools.product(self.times, [2, 4]):
            for name, source in self.sources.items():
                self.data[vid, name, window] = joint_vectors(self.data[vid, 'legacy4', window], self.data[vid, source, window], .75)
        for key in list(self.curves):
            if key[2] == 'fixed4':
                del self.curves[key]
        assert len(self.curves) == 1024
        folder = HERE/'runs'/cfg['joint_endpoint_curve_source_run']
        protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        assert json.loads((folder/'publication_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        assert protocol['inputs'] == archive.protocol['inputs'] and protocol['fold_by_video'] == archive.protocol['fold_by_video']
        assert json.loads((folder/'activity_exemplar_banks.json').read_text(encoding='utf-8')) == self.bank_records
        assert json.loads((folder/'reference_pools.json').read_text(encoding='utf-8')) == self.reference_records
        path = folder/'directed_score_curves.jsonl.gz'
        relative = path.relative_to(ROOT).as_posix()
        blob = subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT, text=True).strip()
        assert blob == subprocess.check_output(['git', 'hash-object', '--no-filters', relative], cwd=ROOT, text=True).strip()
        count = 0
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                if row['representation'] not in ['legacy4', 'assignment4', 'joint75']:
                    continue
                key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
                value = dict(native=np.asarray(row['native_scores']), candidate=np.asarray(row['candidate_scores']), neutral_frames=row['neutral_frames'])
                if key in self.curves:
                    np.testing.assert_array_equal(self.curves[key]['native'], value['native'])
                    np.testing.assert_array_equal(self.curves[key]['candidate'], value['candidate'])
                    assert self.curves[key]['neutral_frames'] == value['neutral_frames']
                else:
                    self.curves[key] = value
                count += 1
        assert count == len(self.curves) == 1536
        self.receipt.pop('dimensions')
        self.receipt.update(representations=cfg['representations'], regional_joint_content_sources=self.sources,
            regional_joint_content_weight=.75, dimensions_by_representation={name: 136 if name in self.sources else 68 for name in cfg['representations']},
            regional_joint_transform='Concatenate sqrt(.25)*activity68 and sqrt(.75)*specified-content68;no further normalization. Weighted squared component distances before nearest-three selection.',
            regional_joint_scope='Three local content pools and W42 global assignment control use same136-dimensional fixed75pct joint metric. Single-source68-dimensional endpoints are historical controls,not a dimension-isolated comparison. No training,new encoder or label changes.',
            joint_endpoint_curve_source_run=folder.name, joint_endpoint_source_git_blob=blob,
            joint_endpoint_source_hashes={name: sha(folder/name) for name in ['protocol.json', 'publication_validation.json', 'activity_exemplar_banks.json', 'reference_pools.json', 'directed_score_curves.jsonl.gz']})

    def pair(self, q, r, fold, rep, window, mode):
        if rep not in self.sources:
            return super().pair(q, r, fold, rep, window, mode)
        source = self.sources[rep]
        bank = self.banks[fold, r, window, mode]
        key = q, r, rep, window
        nkey = key + (mode, fold if mode == 'proposals' else -1)
        qa, qb = self.data[q, 'legacy4', window], self.data[q, source, window]
        ra, rb = self.data[r, 'legacy4', window], self.data[r, source, window]
        if key not in self.positive:
            indices = bank['positive_indices']
            self.positive[key] = weighted_neighbors(qa, qb, ra[indices], rb[indices], {rep: .75})[rep]
        if nkey not in self.negative:
            indices = bank['background_indices']
            self.negative[nkey] = weighted_neighbors(qa, qb, ra[indices], rb[indices], {rep: .75})[rep]
        return self.positive[key], self.negative[nkey]
