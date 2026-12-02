"""Fold-excluded nearest-example scoring from audited, fixed temporal motifs."""
import hashlib
import itertools
import json
import numpy as np
from search import HERE, ROOT, sha
from occupancy_motifs import temporal_motifs, distance_ratio, reference_videos, VIEWS


def interpolate_supported(times, scores, valid, anchors):
    times, scores, anchors = [np.asarray(v, np.float64) for v in [times, scores, anchors]]
    valid = np.asarray(valid, bool)
    assert times.ndim == scores.ndim == anchors.ndim == 1
    assert scores.shape == times.shape == valid.shape
    assert all(np.isfinite(v).all() for v in [times, scores, anchors])
    assert np.all(np.diff(times) > 0) and np.all((scores >= 0) & (scores <= 1))
    indices = np.flatnonzero(valid)
    assert len(indices) >= 2 and np.all(np.diff(indices) == 1)
    supported = (anchors >= times[indices[0]]) & (anchors <= times[indices[-1]])
    cue = np.zeros_like(anchors)
    cue[supported] = np.interp(anchors[supported], times[valid], scores[valid])
    return cue, supported


def mix_supported(base, cue, supported, weight):
    cue = np.asarray(cue, np.float64);supported = np.asarray(supported, bool)
    assert cue.ndim == 1 and cue.shape == supported.shape
    assert np.isfinite(cue).all() and np.all((cue >= 0) & (cue <= 1))
    assert np.isfinite(weight) and 0 <= weight <= 1
    if base is None:
        assert weight == 1
        return np.where(supported, cue, 0.)
    base = np.asarray(base, np.float64)
    assert base.shape == cue.shape and np.isfinite(base).all()
    assert np.all((base >= 0) & (base <= 1))
    # Incomplete new-feature contexts retain the baseline instead of suppressing it.
    return np.where(supported, (1-weight)*base+weight*cue, base)


class OccupancyMotifScores:
    def __init__(self, archive):
        self.archive = archive;self.data = {};self.curves = {}
        checked = HERE/'diagnostics/20261020_occupancy_motifs_v3'
        receipt = json.loads((checked/'receipt.json').read_text(encoding='utf-8'))
        assert receipt['status'] == 'passed' and not receipt['completed_detector_benchmark']
        assert receipt['source_hashes']['occupancy_motifs.py'] == sha(HERE/'occupancy_motifs.py')
        assert all(sha(checked/n) == h for n, h in receipt['outputs'].items())
        source = HERE/'runs/20261020_wave51_border_changes32'
        assert receipt['cohort_protocol_sha256'] == sha(source/'protocol.json')
        original = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
        assert original['inputs'] == archive.protocol['inputs']
        assert original['fold_by_video'] == archive.protocol['fold_by_video']
        folder = HERE/'feature_sets/20261020_border_occupancy_4fps_v1'
        assert all(sha(folder/n) == h for n, h in receipt['input_hashes'].items())
        records = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
        checks = json.loads((checked/'descriptor_checks.json').read_text(encoding='utf-8'))
        fingerprints = {(r['video_id'], r['view'], r['order'], r['half_window_s']):r['descriptor_sha256'] for r in checks}
        banks = json.loads((checked/'reference_banks.json').read_text(encoding='utf-8'))
        self.banks = {(r['video_id'], r['half_window_s']):r for r in banks}
        pools = json.loads((checked/'reference_pools.json').read_text(encoding='utf-8'))
        self.references = {(r['outer_fold'], r['query_video']):r['reference_videos'] for r in pools}
        identity = [{k:r[k] for k in ['id', 'source_group']} for r in original['inputs']]
        for (fold, vid), refs in self.references.items():
            assert refs == reference_videos(identity, original['fold_by_video'], fold, vid)
        for vid, r in records.items():
            path = ROOT/r['source']
            assert sha(path) == r['sha256'] == receipt['input_cache_hashes'][vid]
            with np.load(path) as arrays:
                x = arrays['occupancy'].astype(np.float64)
            for view, order, window in itertools.product(VIEWS, ['signed', 'unordered'], [2, 4]):
                key = vid, view, order, window
                table = temporal_motifs(x, 4, window, view, order)
                assert hashlib.sha256(table['descriptors'].tobytes()).hexdigest() == fingerprints[key]
                self.data[key] = table
        assert len(self.data) == 384 and len(self.banks) == 64 and len(self.references) == 128
        self.receipt = dict(preflight_sha256=sha(checked/'receipt.json'),
            input_hashes={n:sha(checked/n) for n in receipt['outputs']}, descriptor_tables=384,
            feature_receipts_sha256=sha(folder/'receipts.json'), model_calls=0, paid_calls=0)

    def templates(self, fold, vid, view, order, window):
        refs = self.references[fold, vid]
        positive, negative = [], []
        for ref in refs:
            bank = self.banks[ref, window]
            x = self.data[ref, view, order, window]['descriptors']
            positive.append(x[bank['positive_indices']])
            negative.append(x[bank['background_indices']])
        return np.concatenate(positive), np.concatenate(negative)

    def query(self, fold, vid, view, order, window):
        key = fold, vid, view, order, window
        if key not in self.curves:
            table = self.data[vid, view, order, window]
            positive, negative = self.templates(*key)
            result = distance_ratio(table['descriptors'][table['valid']], positive, negative)
            native = np.zeros(len(table['times']))
            native[table['valid']] = result['scores']
            anchors = self.archive.anchors[fold, vid]
            cue, supported = interpolate_supported(table['times'], native, table['valid'], anchors)
            self.curves[key] = dict(native=native, candidate=cue, supported=supported,
                neutral_complete_contexts=int(result['neutral'].sum()),
                positive_examples=len(positive), negative_examples=len(negative))
        return self.curves[key]
