"""W56 fixed projected-state interval energies with unchanged W55 path decoder."""
import hashlib
import json
import numpy as np
from search import HERE, ROOT, sha
from projected_segment_inputs import ProjectedSegmentInputs
from segment_path_model import SegmentPaths
from segment_template_energy import interval_energies
from ordered_segment_energy import ordered_banks, prototypes, energies
from border_change_model import FrozenJointControls


class ProjectedPaths(SegmentPaths):
    def __init__(self, archive, cfg):
        self.archive, self.cfg = archive, cfg
        prep=HERE/'diagnostics'/cfg['projected_preparation']
        guard=json.loads((prep/'preparation_publication_validation.json').read_text())
        assert guard['status']=='passed_preparation_only' and not guard['detector_benchmark_run']
        assert all(sha(prep/n)==h for n,h in guard['hashes'].items())
        audit=json.loads((prep/'receipt.json').read_text())
        assert all(sha(HERE/n)==h for n,h in audit['source_hashes'].items())
        checked=json.loads((prep/'inputs.json').read_text())
        self.views={v:ProjectedSegmentInputs(archive,cfg,v) for v in cfg['views']}
        assert {v:m.receipt for v,m in self.views.items()}==checked
        self.inputs=self.views['positioned']  # Shared media/GT metadata for inherited begin().
        self.controls=FrozenJointControls(archive,cfg); self.expected=self.controls.expected
        assert all(m.references==self.controls.old.references for m in self.views.values())
        self.ordered={v:ordered_banks(m) for v,m in self.views.items()}
        self.receipt=dict(**self.controls.receipt,projected_inputs=checked,
                          preparation_publication_sha256=sha(prep/'preparation_publication_validation.json'))
        self.current=None; self.cache={}; self.table_records=[]

    def energy(self,fold,vid,family):
        self.begin(fold,vid)
        if family not in self.cache:
            view,kind=family.split('/')
            inputs=self.views[view]; m=inputs.moments[vid]; count=0
            if kind=='query_whole': cost=interval_energies(m,self.edges)
            elif kind=='query_halves': cost=energies(m,self.edges)
            else:
                assert kind in ['reference_halves_a0','reference_halves_a025']
                alpha=0. if kind.endswith('_a0') else .25
                c,d=prototypes(inputs,self.ordered[view],fold,vid)
                cost=energies(m,self.edges,c,d,alpha);count=len(c)
            upper=cost[np.triu_indices(len(self.edges),1)]
            digest=hashlib.sha256(upper.astype('<f8').tobytes()).hexdigest()
            self.table_records.append(dict(outer_fold=fold,video_id=vid,energy_family=family,
                intervals=len(upper),upper_sha256=digest,minimum=float(upper.min()),
                maximum=float(upper.max()),reference_templates=count))
            self.cache[family]=(cost,digest)
        return self.cache[family]

    def feature_inputs_unchanged(self):
        folder=HERE/'feature_sets'/self.cfg['feature_set']
        return all(sha(folder/'publication_validation.json')==m.receipt['publication_sha256']
            and all(sha(folder/n)==h for n,h in m.receipt['metadata_hashes'].items())
            and all(sha(ROOT/r['source'])==r['sha256'] for r in m.receipt['records'].values())
            for m in self.views.values())
