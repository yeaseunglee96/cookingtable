"""New dimension-aware adapter; historical W55 inputs remain unchanged."""
import json
import numpy as np
from search import HERE, ROOT, sha
from segment_template_energy import FeatureMoments
from segment_template_inputs import segment_cases, SegmentTemplateInputs


class ProjectedSegmentInputs:
    def __init__(self, archive, cfg, view):
        folder = HERE / 'feature_sets' / cfg['feature_set']
        guard = json.loads((folder / 'publication_validation.json').read_text())
        assert guard['status'] == 'passed' and not guard['completed_detector_benchmark']
        assert all(sha(folder / n) == h for n, h in guard['hashes'].items())
        protocol = json.loads((folder / 'protocol.json').read_text())
        assert view in protocol['views']
        media = [{k: r[k] for k in ['id', 'video', 'video_sha256', 'duration_s']}
                 for r in archive.protocol['inputs']]
        assert media == protocol['inputs']
        records = json.loads((folder / 'receipts.json').read_text())
        self.items = {r['id']: r for r in archive.protocol['inputs']}
        assert set(records) == set(self.items)
        self.folds = archive.protocol['fold_by_video']
        self.groups = {v: r['source_group'] for v, r in self.items.items()}
        self.moments, self.banks, self.references = {}, {}, {}
        for vid, record in sorted(records.items()):
            path = ROOT / record['source']
            assert sha(path) == record['sha256']
            with np.load(path) as data:
                times, x = data['times'].astype(float), data[view].astype(float)
            np.testing.assert_array_equal(times, np.arange(len(times)) / 2)
            assert x.shape == (len(times), protocol['views'][view])
            self.moments[vid] = FeatureMoments(times, x, self.items[vid]['duration_s'])
        for fold in sorted(set(self.folds.values())):
            for vid in sorted(self.items):
                self.references[fold, vid] = sorted(
                    r for r in self.items
                    if self.folds[r] != fold and self.groups[r] != self.groups[vid])
                if self.folds[vid] != fold:
                    self.banks[fold, vid] = segment_cases(
                        self.moments[vid], self.items[vid]['segments'],
                        cfg['annotation_rounding_tolerance_s'])
        assert (len(self.moments), len(self.banks), len(self.references)) == (32, 96, 128)
        self.receipt = dict(view=view, dimensions=protocol['views'][view],
            feature_set=folder.name, publication_sha256=sha(folder/'publication_validation.json'),
            metadata_hashes=guard['hashes'], records=records,
            normalizers=32, outer_training_banks=96, reference_pools=128,
            clipped_instances=sum(b['clipped_instances'] for b in self.banks.values()),
            maximum_rounding_s=max(b['maximum_rounding_s'] for b in self.banks.values()),
            scope='Frozen approved projected cache; per-video unlabeled time-weighted normalization. '
                  'Only outer-training GT segment templates; query source-group excluded. '
                  'Original GT times and durations retained; observed feature support clipped only '
                  'within the fixed 1ms rounding allowance. No decoder/encoder/head/API calls.')

    def prototypes(self, fold, query):
        return SegmentTemplateInputs.prototypes(self, fold, query)
