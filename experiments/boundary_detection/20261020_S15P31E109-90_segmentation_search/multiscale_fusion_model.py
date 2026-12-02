"""Unfitted W59 multiscale score reductions;new source encoders/heads/calls absent."""
import hashlib
import itertools
import json
import numpy as np
from search import HERE,sha
from gated_appearance_saved_model import SavedGatedAppearanceBoundaries
from multiscale_score_fusion import RAW_VIEWS,FORMS,OPERATORS,channel_keys,fuse_aligned


class MultiscaleFusionBoundaries(SavedGatedAppearanceBoundaries):
    def __init__(self,archive,cfg):
        folder=HERE/'runs'/cfg['source_run'];published=folder/'publication_validation.json';publication=json.loads(published.read_text(encoding='utf-8'));assert publication['status']=='passed'
        for name in ['protocol.json','gated_appearance_curves.jsonl.gz','gated_appearance_curve_validation.json','gated_appearance_prediction_validation.json','configurations.json']:
            assert sha(folder/name)==publication['artifact_hashes'][name]
        protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));super().__init__(archive,protocol['config'],folder)
        assert archive.protocol['inputs']==protocol['inputs'] and archive.protocol['fold_by_video']==protocol['fold_by_video']
        prepared=HERE/'diagnostics'/cfg['fusion_preparation'];path=prepared/'receipt.json';receipt=json.loads(path.read_text(encoding='utf-8'))
        assert receipt['status']=='passed_real_fusion_preparation_only' and receipt['aligned_outer_query_panels']==128 and receipt['fused_arrays']==9216
        assert all(sha(HERE/n)==h for n,h in receipt['source_hashes'].items()) and all(sha(prepared/n)==h for n,h in receipt['output_hashes'].items())
        assert all(sha(folder/n)==h for n,h in receipt['input_hashes'].items())
        self.source_receipt=self.receipt;self.cfg=cfg;self.fused={};self.records={}
        self.receipt=dict(source_run=cfg['source_run'],source_publication_sha256=sha(published),source_hashes={n:sha(folder/n) for n in ['protocol.json','gated_appearance_curves.jsonl.gz','gated_appearance_curve_validation.json','gated_appearance_prediction_validation.json','configurations.json']},fusion_preparation_sha256=sha(path),frozen_score_inputs=self.source_receipt,scope='All W59 scores reused at original fold/query/anchors. Fixed 3/6channel reductions;no queryGT/count,new encoder/head/API. Source distance verification/training reuse limitations retained.')

    def cue(self,fold,vid,raw,form,operator,pm,nm):
        key=fold,vid,raw,form,operator,pm,nm
        if key not in self.fused:
            channels=channel_keys(raw,form);matrix=np.asarray([self.candidate[fold,vid,view,width,pm,nm] for view,width in channels]);values=fuse_aligned(matrix,operator)
            self.fused[key]=values
            record_key=fold,vid,raw,form,operator
            if record_key not in self.records:
                self.records[record_key]=dict(outer_fold=fold,video_id=vid,raw_view=raw,form=form,operator=operator,channels=[dict(view=v,half_width_s=w) for v,w in channels],anchors_sha256=hashlib.sha256(np.asarray(self.archive.anchors[fold,vid],dtype='<f8').tobytes()).hexdigest())
        return self.fused[key].copy()

    def prepare_fold(self,fold,items):
        assert {item['id'] for item in items}==set(self.archive.protocol['fold_by_video'])
        for item,raw,form,operator,pm,nm in itertools.product(items,RAW_VIEWS,FORMS,OPERATORS,self.cfg['positive_modes'],self.cfg['negative_modes']):self.cue(fold,item['id'],raw,form,operator,pm,nm)

    def score(self,fold,vid,spec):
        if spec['family']!='multiscale_fusion':return super().score(fold,vid,spec)
        cue=self.cue(fold,vid,spec['raw_view'],spec['form'],spec['operator'],spec['positive_mode'],spec['negative_mode'])
        if spec['base_objective'] is None:assert spec['cue_weight']==1;return cue
        base=super().score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']));weight=spec['cue_weight'];return (1-weight)*base+weight*cue
