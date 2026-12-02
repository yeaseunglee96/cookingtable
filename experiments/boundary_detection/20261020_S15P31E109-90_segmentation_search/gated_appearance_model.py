"""Nonparametric gated-appearance event matching;reuse fixed score/decoder mathematics."""
import json
from search import HERE,sha
from temporal_boundary_model import TemporalBoundaries
from gated_appearance_inputs import GatedAppearanceInputs
from gated_appearance_temporal import VIEWS,WINDOWS
from border_change_model import FrozenJointControls


class GatedAppearanceBoundaries(TemporalBoundaries):
    def __init__(self,archive,cfg):
        self.archive=archive;self.cfg=cfg
        assert cfg['views']==VIEWS and cfg['half_widths_s']==WINDOWS
        assert cfg['neighbors']==3 and cfg['neutral_epsilon']==1e-12
        assert not any(cfg[k] for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
        folder=HERE/'diagnostics'/cfg['preparation'];guard=json.loads((folder/'preparation_publication_validation.json').read_text())
        assert guard['status']=='passed_preparation_only' and not guard['detector_metrics_computed']
        assert all(sha(folder/n)==h for n,h in guard['hashes'].items())
        p=json.loads((folder/'protocol.json').read_text());assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items())
        self.inputs=GatedAppearanceInputs(archive);assert cfg['feature_set']==self.inputs.folder.name
        assert self.inputs.receipt==guard['input_receipt']==p['input_receipt']
        rows=json.loads((folder/'descriptor_checks.json').read_text())
        self.checked={(r['fold'],r['video_id'],r['view'],r['half_width_s'],r['role']):r for r in rows};assert len(rows)==len(self.checked)==5376
        self.controls=FrozenJointControls(archive,cfg);self.expected=self.controls.expected
        assert self.inputs.references==self.controls.old.references
        kernels=['temporal_boundary_model.py','temporal_boundary_banks.py','border_change_model.py','relative_context.py','proposal_context.py']
        self.receipt=dict(**self.controls.receipt,gated_inputs=self.inputs.receipt,
            preparation_publication_sha256=sha(folder/'preparation_publication_validation.json'),descriptor_checks_sha256=sha(folder/'descriptor_checks.json'),score_kernel_sources={n:sha(HERE/n) for n in kernels})
        self.pool_key=None;self.pool={};self.records={};self.cues={}

    def score(self,fold,vid,spec):
        assert spec['family'] in ['frozen_joint75','regrid_joint75','gated_appearance']
        internal=dict(spec,family='temporal_boundary') if spec['family']=='gated_appearance' else spec
        return super().score(fold,vid,internal)

    def feature_inputs_unchanged(self):return self.inputs.inputs_unchanged()
