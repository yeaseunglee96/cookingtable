"""Original control decoders and globally coupled whole-interval segmentation."""
import hashlib
import json
import math
import numpy as np
from search import HERE,ROOT,sha
from segment_template_inputs import SegmentTemplateInputs
from segment_template_energy import interval_energies
from ordered_segment_energy import ordered_banks,prototypes,energies
from segment_path_fast import decode_uncapped
from relative_context import select_positive_candidates


class SegmentPaths:
    def __init__(self,archive,cfg):
        self.archive=archive;self.cfg=cfg
        whole=HERE/'diagnostics'/cfg['whole_preparation'];ordered=HERE/'diagnostics'/cfg['ordered_preparation']
        a=json.loads((whole/'receipt.json').read_text());b=json.loads((ordered/'receipt.json').read_text());published=json.loads((ordered/'preparation_publication_validation.json').read_text())
        assert a['status']==b['status']==published['status']=='passed_preparation_only'
        assert not any(r['detector_benchmark_run'] for r in [a,b,published])
        for folder,record in [(whole,a),(ordered,b)]:
            assert all(sha(HERE/n)==h for n,h in record['source_hashes'].items())
            assert all(sha(folder/n)==h for n,h in record['outputs'].items())
        assert b['parent_preparation_sha256']==sha(whole/'receipt.json')
        assert published['whole_receipt_sha256']==sha(whole/'receipt.json') and published['ordered_receipt_sha256']==sha(ordered/'receipt.json')
        self.inputs=SegmentTemplateInputs(archive,cfg);assert self.inputs.receipt==a['inputs']==b['inputs']
        self.controls=self.inputs.controls;self.expected=self.controls.expected;self.ordered=ordered_banks(self.inputs)
        self.receipt=dict(**self.controls.receipt,segment_inputs=self.inputs.receipt,whole_preparation_sha256=sha(whole/'receipt.json'),ordered_preparation_sha256=sha(ordered/'receipt.json'),preparation_publication_sha256=sha(ordered/'preparation_publication_validation.json'))
        self.current=None;self.cache={};self.table_records=[]

    def resolved(self,fold,spec):return self.controls.resolved(fold,spec)

    def begin(self,fold,vid):
        if self.current!=(fold,vid):
            self.current=(fold,vid);self.cache={}
            self.edges=np.r_[0,self.archive.anchors[fold,vid],self.inputs.items[vid]['duration_s']]

    def energy(self,fold,vid,family):
        self.begin(fold,vid)
        if family not in self.cache:
            m=self.inputs.moments[vid];count=0
            if family=='query_whole':cost=interval_energies(m,self.edges)
            elif family=='query_halves':cost=energies(m,self.edges)
            else:
                alpha={'0':0.,'025':.25,'1':1.}[family.rsplit('_a',1)[1]]
                if family.startswith('reference_whole_'):
                    c,d,_=self.inputs.prototypes(fold,vid);cost=interval_energies(m,self.edges,c,d,alpha)
                else:
                    assert family.startswith('reference_halves_');c,d=prototypes(self.inputs,self.ordered,fold,vid);cost=energies(m,self.edges,c,d,alpha)
                count=len(c)
            upper=cost[np.triu_indices(len(self.edges),1)];digest=hashlib.sha256(upper.astype('<f8').tobytes()).hexdigest()
            record=dict(outer_fold=fold,video_id=vid,energy_family=family,intervals=len(upper),upper_sha256=digest,minimum=float(upper.min()),maximum=float(upper.max()),reference_templates=count)
            self.table_records.append(record);self.cache[family]=(cost,digest)
        return self.cache[family]

    def predict(self,fold,item,spec):
        vid=item['id'];anchors=self.archive.anchors[fold,vid];resolved=self.resolved(fold,spec)
        score=self.controls.score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']))
        if spec['family']!='segment_path':
            cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            times=select_positive_candidates(anchors,score,resolved['spacing_s'],resolved['score_floor'],cap)
            utility=float(sum(score[np.searchsorted(anchors,t)]-resolved['score_floor'] for t in times))
            return times,dict(decoder='original_positive_candidate_dp',objective=utility,sum_boundary_utility=utility,total_energy=0.,negative_utility_cuts=0,energy_table_sha256=None,path_edge_energies=[])
        assert spec['cap_per_min'] is None
        cost,digest=self.energy(fold,vid,spec['energy_family']);result=decode_uncapped(self.edges,score-spec['score_floor'],cost,spec['energy_weight'],spec['spacing_s'])
        ids=[0]+result['edge_indices']+[len(self.edges)-1];path_cost=[float(cost[i,j]) for i,j in zip(ids,ids[1:])]
        utility=[float(score[j-1]-spec['score_floor']) for j in result['edge_indices']]
        assert abs(result['objective']-(sum(utility)-spec['energy_weight']*sum(path_cost)))<=1e-8
        return result['times'],dict(decoder='vectorized_uncapped_interval_dag',objective=result['objective'],sum_boundary_utility=sum(utility),total_energy=sum(path_cost),negative_utility_cuts=sum(v<0 for v in utility),energy_table_sha256=digest,path_edge_energies=path_cost)

    def feature_inputs_unchanged(self):
        folder=HERE/'feature_sets'/self.cfg['feature_set']
        return sha(folder/'publication_validation.json')==self.inputs.receipt['publication_sha256'] and all(sha(folder/n)==h for n,h in self.inputs.receipt['cache_metadata_hashes'].items()) and all(sha(ROOT/r['source'])==r['sha256'] for r in self.inputs.receipt['records'].values())
