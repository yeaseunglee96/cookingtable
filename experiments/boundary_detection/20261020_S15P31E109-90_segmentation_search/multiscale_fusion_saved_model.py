"""Read separately verified saved W60 cues;do not invoke production fusion arithmetic."""
import gzip
import itertools
import json
import numpy as np
from search import HERE,sha
from gated_appearance_saved_model import SavedGatedAppearanceBoundaries


class SavedMultiscaleFusionBoundaries(SavedGatedAppearanceBoundaries):
    def __init__(self,archive,cfg,folder):
        protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));proof=json.loads((folder/'multiscale_fusion_curve_validation.json').read_text(encoding='utf-8'))
        assert proof['status']=='passed' and proof['curves_checked']==2304 and proof['full_arrays_recomputed']==9216 and proof['aligned_panels_checked']==128
        assert all(sha(folder/n)==h for n,h in proof['input_hashes'].items()) and all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
        source=HERE/'runs'/cfg['source_run'];assert all(sha(source/n)==h for n,h in proof['source_input_hashes'].items())
        source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'));super().__init__(archive,source_protocol['config'],source)
        expected=protocol['content_features'];assert self.receipt==expected['frozen_score_inputs']
        assert sha(source/'publication_validation.json')==expected['source_publication_sha256'] and all(sha(source/n)==h for n,h in expected['source_hashes'].items())
        self.fused={}
        with gzip.open(folder/'multiscale_fusion_curves.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line)
                for pm,nm in itertools.product(['exact','augmented'],['uniform','proposals']):
                    key=tuple(row[k] for k in ['outer_fold','video_id','raw_view','form','operator'])+(pm,nm);assert key not in self.fused
                    values=np.asarray(row['scores'][pm+'/'+nm],float);assert values.shape==archive.anchors[key[:2]].shape;self.fused[key]=values
        assert set(self.fused)==set(itertools.product(range(4),sorted(archive.protocol['fold_by_video']),['paired','content'],['contrast','profile','both'],['mean','median','maximum'],['exact','augmented'],['uniform','proposals']))
        self.receipt=expected

    def score(self,fold,vid,spec):
        if spec['family']!='multiscale_fusion':return super().score(fold,vid,spec)
        cue=self.fused[fold,vid,spec['raw_view'],spec['form'],spec['operator'],spec['positive_mode'],spec['negative_mode']]
        if spec['base_objective'] is None:assert spec['cue_weight']==1;return cue.copy()
        weight=spec['cue_weight'];base=super().score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']));return (1-weight)*base+weight*cue
