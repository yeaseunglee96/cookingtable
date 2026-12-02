"""Same joint75 metric;pool exemplars only from retrieved visual source groups."""
import json
import subprocess
import numpy as np
from regional_joint_profile_model import RegionalJointProfiles, configurations
from activity_fusion import profile_ratio
from video_reference_retrieval import METHODS
from search import HERE, ROOT, sha


class RetrievedProfiles(RegionalJointProfiles):
    def __init__(self, archive, cfg):
        super().__init__(archive, cfg)
        assert cfg['retrieval_reference_methods'] == list(METHODS)
        assert cfg['representations'] == ['joint75', *METHODS]
        folder = HERE/'diagnostics'/cfg['retrieval_diagnostic']
        validation = json.loads((folder/'validation.json').read_text(encoding='utf-8'))
        protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        assert validation['status'] == 'passed' and validation['reference_selections_checked'] == 640
        assert protocol['inputs'] == archive.protocol['inputs']
        assert protocol['fold_by_video'] == archive.protocol['fold_by_video']
        assert all(sha(folder/n) == h for n, h in validation['output_hashes'].items())
        files = ['protocol.json', 'validation.json', 'signatures.json', 'reference_subsets.json']
        blobs = {}
        for name in files:
            relative = (folder/name).relative_to(ROOT).as_posix()
            expected = subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT, text=True).strip()
            assert expected == subprocess.check_output(['git', 'hash-object', '--no-filters', relative], cwd=ROOT, text=True).strip()
            blobs[name] = expected
        self.retrieval_records = json.loads((folder/'reference_subsets.json').read_text(encoding='utf-8'))
        self.retrieval_subsets = {}
        groups = {r['id']: r['source_group'] for r in protocol['inputs']}
        for row in self.retrieval_records:
            fold, query, method = row['outer_fold'], row['query_video'], row['method']
            key = fold, query, method
            assert key not in self.retrieval_subsets and method in METHODS
            assert row['eligible_reference_videos'] == self.references[fold, query]
            refs = row['reference_videos']
            assert refs and len(refs) == len(set(refs)) and set(refs) <= set(self.references[fold, query])
            assert all(groups[r] != groups[query] and protocol['fold_by_video'][r] != fold for r in refs)
            assert len({groups[r] for r in refs}) == METHODS[method][1]
            self.retrieval_subsets[key] = refs
        assert len(self.retrieval_subsets) == 640
        self.curves = {key: value for key, value in self.curves.items() if key[2] == 'joint75'}
        assert len(self.curves) == 512
        for vid in self.times:
            for window in [2, 4]:
                for method in METHODS:
                    self.data[vid, method, window] = self.data[vid, 'joint75', window]
        self.receipt.update(representations=cfg['representations'],
            dimensions_by_representation={name: 136 for name in cfg['representations']},
            retrieval_diagnostic=folder.name, retrieval_source_git_blobs=blobs,
            retrieval_source_hashes={n: sha(folder/n) for n in files},
            retrieval_methods=cfg['retrieval_reference_methods'], retrieved_reference_sets=640,
            retrieval_rule='Cached whole-video CLIP/DINO cosine to equal-video source-group centroids,excluded pool first. CLIP3,DINO3,mixed1/3/7 groups;all permitted videos in selected groups.',
            retrieval_score_rule='Original joint75 squared distances;global nearest3 positive and background exemplars only inside retrieved groups;ratio n/(p+n),neutral.5 if total<=1e-12.',
            retrieval_scope='Only reference-pool restriction changes;fixed descriptors,banks,candidates and decoder grid. Offline whole-video signatures;no query labels,new fitted head,encoder or paid calls.')

    def query(self, fold, vid, rep, window, mode):
        if rep == 'joint75':
            return super().query(fold, vid, rep, window, mode)
        assert rep in METHODS
        key = fold, vid, rep, window, mode
        if key not in self.curves:
            refs = self.retrieval_subsets[fold, vid, rep]
            pairs = [self.pair(vid, ref, fold, 'joint75', window, mode) for ref in refs]
            native, neutral = profile_ratio(pairs, 3, 1e-12)
            self.curves[key] = dict(native=native, neutral_frames=neutral,
                candidate=np.interp(self.archive.anchors[fold, vid], self.times[vid], native))
        return self.curves[key]
