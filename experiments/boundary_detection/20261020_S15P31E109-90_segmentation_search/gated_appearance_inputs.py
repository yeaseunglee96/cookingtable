"""Guarded exact-time event banks for fixed motion-gated appearance;no trained head."""
import json
import numpy as np
from search import HERE, ROOT, sha
from temporal_boundary_inputs import TemporalBoundaryInputs
from temporal_boundary_banks import boundary_bank
from gated_appearance_temporal import load_moments, descriptor, view_spec, VIEWS, WINDOWS


class GatedAppearanceInputs(TemporalBoundaryInputs):
    def __init__(self, archive):
        self.archive = archive;self.folder = HERE/'feature_sets/20261021_motion_gated_appearance_v1'
        guard = json.loads((self.folder/'publication_validation.json').read_text(encoding='utf-8'))
        assert guard['status'] == 'passed_preparation_only' and not guard['completed_detector_benchmark'] and not guard['detector_metrics_computed']
        assert guard['native_frames'] == 35524 and guard['saved_coordinates_independently_replayed'] == 90941440
        assert guard['label_inputs'] == guard['new_encoder_forwards'] == guard['new_trainable_heads'] == guard['paid_calls'] == 0
        assert all(sha(self.folder/n) == h for n, h in guard['hashes'].items())
        protocol = json.loads((self.folder/'protocol.json').read_text(encoding='utf-8'))
        assert all(sha(HERE/n) == h for n, h in protocol['source_hashes'].items())
        math_path = HERE/'diagnostics/20261021_gated_temporal_synthetic_v1/receipt.json'
        math = json.loads(math_path.read_text(encoding='utf-8'))
        assert math['status'] == 'passed_synthetic_math_only' and math['full_arrays_compared'] == 24 and math['maximum_float64_error'] <= 1e-9
        assert all(sha(HERE/n) == h for n, h in math['source_hashes'].items())
        assert all(sha(math_path.parent/n) == h for n, h in math['outputs'].items())
        self.items = {i['id']: i for i in archive.protocol['inputs']}
        media = [{k: i[k] for k in ['id', 'video', 'video_sha256', 'duration_s']} for i in archive.protocol['inputs']]
        assert protocol['inputs'] == media and len(media) == 32
        self.folds = archive.protocol['fold_by_video'];self.groups = {v: i['source_group'] for v, i in self.items.items()}
        self.views = VIEWS.copy();self.windows = WINDOWS.copy();self.moments = {}
        records = json.loads((self.folder/'receipts.json').read_text(encoding='utf-8'))
        assert records == guard['local_cache_manifest'] and set(records) == set(self.items)
        normalizers = 0
        for vid, record in records.items():
            assert sha(ROOT/record['source']) == record['sha256']
            loaded = load_moments(ROOT/record['source'], self.items[vid]['duration_s']);normalizers += len(loaded)
            for view in self.views:
                kind, _ = view_spec(view);self.moments[vid, view] = loaded[kind]
        assert normalizers == 128
        assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in self.items.values())
        old = json.loads((archive.folder/'reference_pools.json').read_text(encoding='utf-8'))
        oldrefs = {(r['outer_fold'], r['query_video']): r['reference_videos'] for r in old}
        self.banks = {};self.references = {}
        for fold in sorted(set(self.folds.values())):
            for vid, item in sorted(self.items.items()):
                refs = sorted(v for v in self.items if self.folds[v] != fold and self.groups[v] != self.groups[vid])
                assert refs == oldrefs[fold, vid];self.references[fold, vid] = refs
                if self.folds[vid] != fold:self.banks[fold, vid] = boundary_bank([b['time_s'] for b in item['boundaries']], archive.anchors[fold, vid], item['duration_s'])
        assert len(self.banks) == 96 and len(self.references) == 128 and len(set(self.groups.values())) == 22
        names = ['gated_appearance_inputs.py', 'gated_appearance_temporal.py', 'motion_temporal_features.py',
                 'temporal_boundary_inputs.py', 'temporal_boundary_banks.py', 'temporal_bin_features.py',
                 'segment_template_energy.py', 'GATED_APPEARANCE_INPUT_PROTOCOL.md']
        self.receipt = dict(feature_set=self.folder.name, feature_publication_sha256=sha(self.folder/'publication_validation.json'),
             feature_metadata_hashes=guard['hashes'], feature_records=records, adapter_source_hashes={n: sha(HERE/n) for n in names},
             synthetic_math_receipt_sha256=sha(math_path), views=self.views, half_widths_s=self.windows,
             raw_normalizers=128, outer_training_banks=96, reference_pools=128, score_archive=archive.receipt,
             reference_pools_sha256=sha(archive.folder/'reference_pools.json'),
             scope='Fixed gated appearance with shared per-raw-view normalizers and exact-time3bin forms. Only outer-training labels create event banks;query outer fold/source group excluded. No human density/count/timestamp edits,new encoder/head/API. Development exposure and training-case reuse remain limitations.')

    def features(self, vid, view, window, times):
        assert view in self.views and window in self.windows
        times = np.asarray(times, float);m = self.moments[vid, view];_, mode = view_spec(view)
        return descriptor(m, times, window, mode) if len(times) else np.empty((0, 3*m.values.shape[1]))

    def inputs_unchanged(self):
        r = self.receipt
        return (sha(self.folder/'publication_validation.json') == r['feature_publication_sha256']
                and all(sha(self.folder/n) == h for n, h in r['feature_metadata_hashes'].items())
                and all(sha(HERE/n) == h for n, h in r['adapter_source_hashes'].items())
                and sha(HERE/'diagnostics/20261021_gated_temporal_synthetic_v1/receipt.json') == r['synthetic_math_receipt_sha256']
                and all(sha(ROOT/x['source']) == x['sha256'] for x in r['feature_records'].values()))
