"""Read verified W53 scores for timestamp/utility audit,without recomputing distances."""
import gzip
import itertools
import json
import numpy as np
from search import HERE,sha
from border_change_model import FrozenJointControls


class SavedReciprocalProfiles(FrozenJointControls):
    def __init__(self,archive,cfg,folder):
        super().__init__(archive,cfg)
        protocol=json.loads((folder/'protocol.json').read_text());proof=json.loads((folder/'reciprocal_curve_validation.json').read_text())
        assert proof['status']=='passed' and proof['curves_checked']==2048 and proof['one_way_arrays_exact']==512
        assert all(sha(folder/n)==h for n,h in proof['input_hashes'].items())
        assert all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
        expected_receipt=protocol['content_features']
        assert all(expected_receipt[k]==v for k,v in self.receipt.items())
        self.candidate={}
        with gzip.open(folder/'reciprocal_score_curves.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['outer_fold'],r['video_id'],r['profile_window_s'],r['negative_mode'],r['method'];assert key not in self.candidate
                self.candidate[key]=np.asarray(r['candidate_scores'],float)
                assert self.candidate[key].shape==archive.anchors[key[:2]].shape
        assert set(self.candidate)==set(itertools.product(range(4),sorted(archive.protocol['fold_by_video']),cfg['profile_windows_s'],cfg['negative_modes'],cfg['methods']))
        self.receipt=expected_receipt

    def score(self,fold,vid,spec):
        if spec['family'] in ['frozen_joint75','regrid_joint75']:return super().score(fold,vid,spec)
        cue=self.candidate[fold,vid,spec['profile_window_s'],spec['negative_mode'],spec['method']]
        if spec['base_objective'] is None:assert spec['profile_weight']==1;return cue.copy()
        base=self.old.score(fold,vid,self.frozen[fold,spec['base_objective']]);w=spec['profile_weight']
        return (1-w)*base+w*cue
