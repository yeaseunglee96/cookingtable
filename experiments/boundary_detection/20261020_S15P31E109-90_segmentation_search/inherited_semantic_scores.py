"""Reconstruct the two frozen W33 proposal-background score policies,no training."""
import gzip
import json
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha
from relative_context import describe
from context_neighbor_pool import nearest_k_squared,pooled_ratio
from spatial_context_input import attach_spatial
from proposal_context import source_support,mix_score


class InheritedSemanticScores:
    def __init__(self,source_name):
        assert source_name=='20261020_wave33_relative_context32/p'
        self.source=HERE/'runs'/source_name;self.root=self.source.parent
        assert json.loads((self.root/'publication_validation.json').read_text(encoding='utf-8'))['status']=='passed'
        self.protocol=json.loads((self.source/'protocol.json').read_text(encoding='utf-8'));self.items=self.protocol['inputs'];self.folds=self.protocol['fold_by_video']
        self.by_id={item['id']:item for item in self.items};assert len(self.by_id)==32
        self.selected={(r['fold'],r['objective']):r for r in json.loads((self.source/'selected_by_fold.json').read_text(encoding='utf-8'))};assert len(self.selected)==8
        self.pool_records=json.loads((self.root/'proposal_pools.json').read_text(encoding='utf-8'))
        self.pools={(r['outer_fold'],r['video_id']):r for r in self.pool_records}
        self.bank_records=json.loads((self.root/'exemplar_banks.json').read_text(encoding='utf-8'))
        self.banks={(r['outer_fold'],r['video_id'],r['window_s'],r['negative_mode']):r for r in self.bank_records}
        self.references={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in json.loads((self.root/'reference_pools.json').read_text(encoding='utf-8'))}
        assert len(self.pools)==len(self.references)==128 and len(self.banks)==512
        self.data={};self.classic={};old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
        for item in self.items:
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256']
            r=self.protocol['feature_receipts'][vid];assert sha(ROOT/r['source'])==r['sha256']
            with np.load(ROOT/r['source']) as cache:self.data[vid]={key:cache[key].copy() for key in cache.files}
            r=old[vid];assert sha(ROOT/r['source'])==r['sha256']
            with np.load(ROOT/r['source']) as cache:self.classic[vid]=base.signals({key:cache[key].copy() for key in cache.files})['hsv_full']
        spatial=attach_spatial(self.data,self.items,self.protocol['config'])
        assert spatial['records']==self.protocol['spatial_features']['records']
        self.descriptors={};self.positive={};self.negative={};self.scores={}
        wanted={(r['config_id'],item['id']) for (fold,policy),r in self.selected.items() for item in self.items if self.folds[item['id']]==fold}
        found={}
        with gzip.open(self.source/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=r['config_id'],r['video_id']
                if key in wanted:assert key not in found;found[key]=r['times_s']
        assert set(found)==wanted
        self.expected={(policy,item['id']):found[self.selected[self.folds[item['id']],policy]['config_id'],item['id']] for policy in ['boundary_f1','interval_iou'] for item in self.items}
        self.receipt=dict(source_run=source_name,source_protocol_sha256=sha(self.source/'protocol.json'),selected_by_fold_sha256=sha(self.source/'selected_by_fold.json'),
            source_predictions_sha256=sha(self.source/'predictions.jsonl.gz'),root_source_hashes={name:sha(self.root/name) for name in ['proposal_pools.json','exemplar_banks.json','reference_pools.json','publication_validation.json']},
            scope='Two frozen fold-specific score policies,not the whole original hyperparameter grid. Same outer-training data reused;development exposure persists.')

    def vectors(self,vid,encoder,window,mode):
        key=vid,encoder,window,mode
        if key not in self.descriptors:self.descriptors[key]=describe(self.data[vid][encoder],window,mode)
        return self.descriptors[key]

    def score(self,vid,fold,policy):
        resolved=self.selected[fold,policy];spec=resolved['configuration'];cache_key=fold,vid,resolved['config_id']
        if cache_key in self.scores:return self.scores[cache_key]
        encoder=spec['encoder'];window=spec['window_s'];mode=spec.get('descriptor_mode','transition');pairs=[]
        for ref in self.references[fold,vid]:
            assert self.folds[ref]!=fold and self.by_id[ref]['source_group']!=self.by_id[vid]['source_group']
            key=vid,ref,encoder,window,mode;nkey=key+(spec['negative_mode'],fold)
            bank=self.banks[fold,ref,window,spec['negative_mode']]
            if key not in self.positive:self.positive[key]=nearest_k_squared(self.vectors(vid,encoder,window,mode),self.vectors(ref,encoder,window,mode)[bank['positive_indices']],3)
            if nkey not in self.negative:self.negative[nkey]=nearest_k_squared(self.vectors(vid,encoder,window,mode),self.vectors(ref,encoder,window,mode)[bank['background_indices']],3)
            pairs.append((self.positive[key],self.negative[nkey]))
        ratio=pooled_ratio(pairs,3);pool=self.pools[fold,vid];anchors=np.asarray(pool['union_times_s'],float)
        template=np.interp(anchors,self.data[vid]['times'],ratio)
        hsv=np.interp(anchors,self.data[vid]['times'],base.rank(self.classic[vid]))
        support=source_support(anchors,[(r['source'],r['times_s']) for r in pool['sources']],self.protocol['config']['support_radius_s'])
        score=mix_score(template,hsv,support,spec['mixture']);self.scores[cache_key]=score
        return score
