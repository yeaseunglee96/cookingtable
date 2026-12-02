"""Same joint75 descriptors/banks;five unfitted paired reference aggregations."""
import numpy as np
from regional_joint_profile_model import RegionalJointProfiles, configurations
from paired_reference_pool import paired_reference_scores, METHODS


class PairedProfiles(RegionalJointProfiles):
    def __init__(self, archive, cfg):
        super().__init__(archive, cfg)
        assert cfg['paired_reference_methods'] == METHODS
        assert cfg['representations'] == ['joint75', *METHODS]
        self.curves = {key: value for key, value in self.curves.items() if key[2] == 'joint75'}
        assert len(self.curves) == 512
        self.groups = {item['id']: item['source_group'] for item in archive.protocol['inputs']}
        for vid in self.times:
            for window in [2, 4]:
                for rep in METHODS:
                    self.data[vid, rep, window] = self.data[vid, 'joint75', window]
        self.receipt.update(representations=cfg['representations'], paired_reference_methods=METHODS,
            dimensions_by_representation={name: 136 for name in cfg['representations']},
            paired_reference_sampling='All query centers and reference examples retain4fps;existing512 banks/128 excluded pools unchanged.',
            paired_reference_rule='Nearest3 positive/background distances inside each reference;ratio=n/(p+n),neutral.5 at<=1e-12. Select nearest1/3/7 references by p+n,ID ties;or equal-source-group means/median of group means.',
            paired_reference_scope='Only aggregation changes from joint75;fixed descriptor weight.75,all136 dimensions,same candidate universe and decoder grid. No fitted parameters,new encoders,heads or paid calls.')

    def query(self, fold, vid, rep, window, mode):
        if rep == 'joint75':
            return super().query(fold, vid, rep, window, mode)
        assert rep in METHODS
        key = fold, vid, rep, window, mode
        if key not in self.curves:
            refs = self.references[fold, vid]
            pairs = [self.pair(vid, ref, fold, 'joint75', window, mode) for ref in refs]
            result = paired_reference_scores(pairs, refs, [self.groups[ref] for ref in refs])
            for name, row in result.items():
                self.curves[fold, vid, name, window, mode] = dict(**row,
                    candidate=np.interp(self.archive.anchors[fold, vid], self.times[vid], row['native']))
        return self.curves[key]
