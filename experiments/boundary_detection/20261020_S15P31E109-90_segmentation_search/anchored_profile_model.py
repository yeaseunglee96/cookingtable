"""Center-anchored local alignment;fixed2fps queries and unchanged4fps banks."""
import numpy as np
from regional_joint_profile_model import RegionalJointProfiles, configurations
from anchored_profile_dtw import anchored_distances, profile_sequences
from activity_fusion import profile_ratio


def nearest_aligned(query, examples, band):
    distances = anchored_distances(query, examples, band=band)
    count = min(3, len(examples))
    return np.sort(np.partition(distances, count-1, axis=1)[:, :count], axis=1)


class AnchoredProfiles(RegionalJointProfiles):
    def __init__(self, archive, cfg):
        super().__init__(archive, cfg)
        self.bands = cfg['anchored_profile_bands']
        assert self.bands == {'diag2': 0, 'warp1': 1, 'warp2': 2}
        assert cfg['anchored_query_stride'] == 2
        assert cfg['representations'] == ['legacy4', 'assignment4', 'joint75', 'diag2', 'warp1', 'warp2']
        self.sequences = {(vid, window): profile_sequences(self.data[vid, 'joint75', window])
                          for vid in self.times for window in [2, 4]}
        for vid in self.times:
            for window in [2, 4]:
                for rep in self.bands:
                    # Full reference descriptors are retained;only query centers subsample.
                    self.data[vid, rep, window] = self.data[vid, 'joint75', window]
        self.receipt.update(representations=cfg['representations'], anchored_profile_bands=self.bands,
            anchored_query_stride=2, native_fps_by_representation={rep: 2 if rep in self.bands else 4 for rep in cfg['representations']},
            dimensions_by_representation={rep: 68 if rep in ['legacy4', 'assignment4'] else 136 for rep in cfg['representations']},
            alignment='17 time lags x8 channels;sum squared costs;fixed start,center8,end;band0/1/2 separately on each side;center counted once;no length normalization.',
            reference_sampling='Original4fps reference indices and all512 banks unchanged;queries use times[::2] without GT-dependent sampling. Candidate scores interpolate on original archive anchors.',
            alignment_scope='Diagonal2fps control separates center sampling from time warping. All3 use same direct-cost kernel/nearest-three pooling. Old3 representations retain exact committed4fps curves. No fitted weights,new encoders,heads,labels or paid calls.')

    def native_times(self, vid, rep):
        return self.times[vid][::2] if rep in self.bands else self.times[vid]

    def pair(self, q, r, fold, rep, window, mode):
        if rep not in self.bands:
            return super().pair(q, r, fold, rep, window, mode)
        bank = self.banks[fold, r, window, mode]
        key = q, r, rep, window
        nkey = key + (mode, fold if mode == 'proposals' else -1)
        query, reference = self.sequences[q, window][::2], self.sequences[r, window]
        if key not in self.positive:
            self.positive[key] = nearest_aligned(query, reference[bank['positive_indices']], self.bands[rep])
        if nkey not in self.negative:
            self.negative[nkey] = nearest_aligned(query, reference[bank['background_indices']], self.bands[rep])
        return self.positive[key], self.negative[nkey]

    def query(self, fold, vid, rep, window, mode):
        if rep not in self.bands:
            return super().query(fold, vid, rep, window, mode)
        key = fold, vid, rep, window, mode
        if key not in self.curves:
            native, neutral = profile_ratio([self.pair(vid, ref, fold, rep, window, mode)
                                             for ref in self.references[fold, vid]], 3, 1e-12)
            candidate = np.interp(self.archive.anchors[fold, vid], self.native_times(vid, rep), native)
            self.curves[key] = dict(native=native, candidate=candidate, neutral_frames=neutral)
        return self.curves[key]
