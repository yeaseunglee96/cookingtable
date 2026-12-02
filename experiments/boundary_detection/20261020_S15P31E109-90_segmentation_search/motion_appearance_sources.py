"""Require fully published inputs for prospective motion-gated appearance."""
import json
from search import HERE, ROOT, sha


def read(path):return json.loads(path.read_text(encoding='utf-8'))


class MotionAppearanceSources:
    def __init__(self):
        self.dino = HERE/'feature_sets/20261020_dino_projected_set_states_v1'
        self.motion = HERE/'feature_sets/20261021_classical_motion_boundaries_v1'
        # Read both publications before creating any derived output directory.
        dg = read(self.dino/'publication_validation.json');mg = read(self.motion/'publication_validation.json')
        assert dg['status'] == 'passed' and mg['status'] == 'passed_preparation_only'
        assert not mg['completed_detector_benchmark'] and not mg['detector_metrics_computed']
        assert mg['native_frames'] == 35524 and mg['sampled_flow_arrays_exact'] == 96
        assert mg['label_inputs'] == mg['new_encoder_inference'] == mg['new_trainable_heads'] == mg['paid_calls'] == 0
        for folder, guard in [(self.dino, dg), (self.motion, mg)]:
            assert all(sha(folder/n) == value for n, value in guard['hashes'].items())
        dp = read(self.dino/'protocol.json');mp = read(self.motion/'protocol.json')
        assert dp['inputs'] == mp['inputs'] and len(dp['inputs']) == 32
        assert all(set(i) == {'id', 'video', 'video_sha256', 'duration_s'} for i in dp['inputs'])
        self.items = {i['id']: i for i in dp['inputs']}
        self.appearance = read(self.dino/'receipts.json');self.flow = read(self.motion/'receipts.json')
        assert set(self.items) == set(self.appearance) == set(self.flow)
        self.geometry = {vid: row['geometry'] for vid, row in dp['source_records'].items()}
        geometry = HERE/'diagnostics/20261021_motion_appearance_geometry_v1/receipt.json'
        timing = HERE/'diagnostics/20261021_motion_appearance_timing_v1/receipt.json'
        for path, status in [(geometry, 'passed_geometry_math_only'), (timing, 'passed_count_derived_timing_math_only')]:
            proof = read(path);assert proof['status'] == status and proof['videos'] == 32
            assert all(sha(HERE/n) == h for n, h in proof['source_hashes'].items())
            assert all(sha(path.parent/n) == h for n, h in proof['outputs'].items())
        assert read(geometry)['dino_protocol_sha256'] == sha(self.dino/'protocol.json')
        assert read(geometry)['dino_publication_sha256'] == sha(self.dino/'publication_validation.json')
        assert all(sha(HERE/n) == h for n, h in read(timing)['input_hashes'].items())
        paths = [geometry, timing]
        for folder, guard in [(self.dino, dg), (self.motion, mg)]:
            paths += [folder/'publication_validation.json']+[folder/n for n in guard['hashes']]
        self.hashes = {p.relative_to(HERE).as_posix(): sha(p) for p in paths}
        self.receipt = dict(metadata_hashes=self.hashes, appearance_records=self.appearance,
                            motion_records=self.flow, geometry=self.geometry,
                            historical_encoder_usage=dg['source_encoder_usage'])
        assert self.unchanged()

    def unchanged(self):
        return (all(sha(HERE/n) == h for n, h in self.hashes.items())
                and all(sha(ROOT/r['source']) == r['sha256'] for records in [self.appearance, self.flow] for r in records.values())
                and all(sha(ROOT/i['video']) == i['video_sha256'] for i in self.items.values()))
