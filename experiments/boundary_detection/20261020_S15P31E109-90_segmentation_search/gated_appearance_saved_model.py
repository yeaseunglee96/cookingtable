"""Read independently verified W59 gated-appearance cues for selector and review diagnostics."""
import gzip
import itertools
import json
import numpy as np
from search import HERE,sha
from border_change_model import FrozenJointControls


class SavedGatedAppearanceBoundaries(FrozenJointControls):
    def __init__(self,archive,cfg,folder):
        super().__init__(archive,cfg)
        protocol=json.loads((folder/'protocol.json').read_text());proof=json.loads((folder/'gated_appearance_curve_validation.json').read_text())
        assert proof['status']=='passed' and proof['curves_checked']==3072 and proof['heldout_curves_fully_recomputed']==768
        assert all(sha(folder/n)==h for n,h in proof['input_hashes'].items())
        assert all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
        expected=protocol['content_features'];assert all(expected[k]==v for k,v in self.receipt.items())
        self.candidate={}
        with gzip.open(folder/'gated_appearance_curves.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line)
                for pm in cfg['positive_modes']:
                    for nm in cfg['negative_modes']:
                        key=r['outer_fold'],r['video_id'],r['view'],r['half_width_s'],pm,nm
                        assert key not in self.candidate
                        self.candidate[key]=np.asarray(r['scores'][pm+'/'+nm],float)
                        assert self.candidate[key].shape==archive.anchors[key[:2]].shape
        assert set(self.candidate)==set(itertools.product(range(4),sorted(archive.protocol['fold_by_video']),cfg['views'],cfg['half_widths_s'],cfg['positive_modes'],cfg['negative_modes']))
        self.receipt=expected

    def score(self,fold,vid,spec):
        if spec['family']!='gated_appearance':return super().score(fold,vid,spec)
        cue=self.candidate[fold,vid,spec['view'],spec['half_width_s'],spec['positive_mode'],spec['negative_mode']]
        if spec['base_objective'] is None:assert spec['cue_weight']==1;return cue.copy()
        w=spec['cue_weight'];base=super().score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']))
        return (1-w)*base+w*cue
