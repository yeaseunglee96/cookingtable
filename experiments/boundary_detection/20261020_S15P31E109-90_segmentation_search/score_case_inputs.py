"""Same-outer-fold cached score descriptors and outer-training reference cases."""
import gzip
import itertools
import json
import numpy as np
from search import HERE,sha
from border_change_model import FrozenJointControls
from score_case_features import descriptors,reference_cases
from score_case_neighbors import case_scores


class ScoreCaseInputs:
    def __init__(self,archive,cfg):
        self.archive=archive;self.cfg=cfg;source=HERE/'runs'/cfg['source_run']
        publication=json.loads((source/'publication_validation.json').read_text());assert publication['status']=='passed'
        protocol=json.loads((source/'protocol.json').read_text());assert protocol['inputs']==archive.protocol['inputs'] and protocol['fold_by_video']==archive.protocol['fold_by_video']
        path=source/'reciprocal_score_curves.jsonl.gz';assert sha(path)==publication['artifact_hashes'][path.name]
        self.controls=FrozenJointControls(archive,cfg);self.items={r['id']:r for r in protocol['inputs']}
        self.folds=protocol['fold_by_video'];self.groups={r['id']:r['source_group'] for r in protocol['inputs']}
        channels=list(itertools.product(cfg['methods'],cfg['profile_windows_s'],cfg['negative_modes']));assert len(channels)==16
        self.channel_order=channels;raw={}
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['outer_fold'],r['video_id'];channel=r['method'],r['profile_window_s'],r['negative_mode']
                assert channel in channels and r['fps']==4 and r['time_origin_s']==0
                table=raw.setdefault(key,{});assert channel not in table
                table[channel]=(np.asarray(r['native_scores'],float),np.asarray(r['candidate_scores'],float))
        assert set(raw)==set(archive.anchors)
        self.native={};self.base={};self.features={};self.centers={};self.banks={};self.references={}
        for (fold,vid),table in raw.items():
            assert set(table)==set(channels)
            native=np.column_stack([table[c][0] for c in channels]);times=np.arange(len(native))/4
            anchors=archive.anchors[fold,vid]
            assert all(v[1].shape==anchors.shape for v in table.values())
            base=np.column_stack([self.controls.score(fold,vid,dict(family='frozen_joint75',base_objective=o)) for o in ['boundary_f1','interval_iou']])
            self.native[fold,vid]=(times,native);self.base[fold,vid]=base
            for view in cfg['feature_views']:
                assert view in ['point_raw','point_center','context_raw','context_center']
                result=descriptors(anchors,base,times,native,view.startswith('context'),view.endswith('center'))
                self.features[fold,vid,view]=result['values'];self.centers[fold,vid,view]=result['center']
            point=self.features[fold,vid,'point_raw']*np.sqrt(18)
            np.testing.assert_allclose(point[:,2:],np.column_stack([table[c][1] for c in channels]),atol=2e-12,rtol=0)
            refs=sorted(r for r in self.items if self.folds[r]!=fold and self.groups[r]!=self.groups[vid])
            assert refs==self.controls.old.references[fold,vid]
            self.references[fold,vid]=refs
            # Crucial:do not access held-out boundaries when constructing cases.
            if self.folds[vid]!=fold:
                self.banks[fold,vid]=reference_cases(anchors,[r['time_s'] for r in self.items[vid]['boundaries']],
                    cfg['positive_tolerance_s'],cfg['negative_margin_s'],cfg['negative_stride_s'])
        assert len(self.features)==512 and len(self.banks)==96 and len(self.references)==128
        self.receipt=dict(source_run=cfg['source_run'],source_publication_sha256=sha(source/'publication_validation.json'),
            source_curves_sha256=sha(path),archive=archive.receipt,frozen_controls=self.controls.receipt,
            channel_order=channels,feature_views=cfg['feature_views'],descriptor_tables=512,outer_training_case_banks=96,
            case_parameters={k:cfg[k] for k in ['positive_tolerance_s','negative_margin_s','negative_stride_s','neighbors']},
            scope='All score channels use the same outer fold as query/cases. No held-out-fold case banks. Training labels reused within training feature construction;outer fold excluded. No new model/head inference or paid calls.')

    def templates(self,fold,query,view):
        positive=[];negative=[];pg=[];ng=[]
        for ref in self.references[fold,query]:
            assert self.folds[ref]!=fold and self.groups[ref]!=self.groups[query]
            bank=self.banks[fold,ref];x=self.features[fold,ref,view]
            if len(bank['positive']):positive.append(x[bank['positive']]);pg.extend([self.groups[ref]]*len(bank['positive']))
            if len(bank['negative']):negative.append(x[bank['negative']]);ng.extend([self.groups[ref]]*len(bank['negative']))
        assert positive and negative,'Do not invent missing global prototype classes'
        return np.concatenate(positive),np.concatenate(negative),np.array(pg),np.array(ng)

    def score(self,fold,query,view,aggregation):
        assert aggregation in ['pooled','group_min']
        p,n,pg,ng=self.templates(fold,query,view)
        return case_scores(self.features[fold,query,view],p,n,pg,ng,self.cfg['neighbors'],aggregation=='group_min')
