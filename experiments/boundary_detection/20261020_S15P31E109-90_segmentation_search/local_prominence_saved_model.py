"""Saved independently checked W61 arrays; do not rerun production transforms."""
import gzip
import json
import numpy as np
from search import HERE, sha
from local_prominence_model import LocalProminenceBoundaries


class SavedLocalProminenceBoundaries(LocalProminenceBoundaries):
    def __init__(self, archive, cfg, folder):
        super().__init__(archive, cfg)
        protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
        proof = json.loads((folder/'local_prominence_curve_validation.json').read_text(encoding='utf-8'))
        assert proof['status'] == 'passed'
        assert (proof['curves_checked'], proof['full_arrays_recomputed'], proof['aligned_panels_checked'], proof['coordinates_recomputed']) == (9216, 36864, 128, 7923744)
        assert all(sha(folder/n) == h for n, h in proof['input_hashes'].items())
        assert all(sha(HERE/n) == h for n, h in proof['source_hashes'].items())
        source = HERE/'runs'/cfg['source_run']
        assert all(sha(source/n) == h for n, h in proof['source_input_hashes'].items())
        assert self.receipt == protocol['content_features']
        self.transformed = {}
        with gzip.open(folder/'local_prominence_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                r = json.loads(line)
                head = tuple(r[k] for k in ['outer_fold', 'video_id', 'raw_view', 'form', 'operator'])
                for modes, values in r['scores'].items():
                    pm, nm = modes.split('/')
                    key = head+(pm, nm, r['method'])
                    assert key not in self.transformed
                    a = np.asarray(values, dtype=float)
                    assert a.shape == archive.anchors[head[:2]].shape
                    self.transformed[key] = a
        expected = {key+(m,) for key in self.saved.fused for m in cfg['methods'] if m != 'raw'}
        assert set(self.transformed) == expected and len(expected) == 36864

    def cue(self, fold, vid, raw, form, operator, pm, nm, method):
        key = fold, vid, raw, form, operator, pm, nm
        return self.saved.fused[key] if method == 'raw' else self.transformed[key+(method,)]
