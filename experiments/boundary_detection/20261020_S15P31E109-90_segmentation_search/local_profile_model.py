"""Same-dimension region pools with frozen group-excluded boundary exemplars."""
import gzip
import itertools
import json
import subprocess
import numpy as np
from search import HERE, ROOT, sha, config_id
from content_profile_model import ContentProfiles


def configurations(cfg):
    result = {}
    for run, objective in itertools.product(cfg['control_runs'], ['boundary_f1', 'interval_iou']):
        spec = dict(family='inherited', source_run=run, source_objective=objective)
        result[config_id(spec)] = spec
    choices = [('profile_only', None, 1.)] + [('hybrid_'+p, p, w) for p, w in itertools.product(['boundary_f1', 'interval_iou'], cfg['hybrid_profile_weights'])]
    for (family, policy, weight), rep, window, negative, floor, spacing, cap in itertools.product(choices, cfg['representations'], cfg['profile_windows_s'], cfg['negative_modes'], cfg['floors'], cfg['spacing_s'], cfg['cap_per_min']):
        spec = dict(family=family, base_policy=policy, profile_weight=weight, representation=rep, profile_window_s=window, negative_mode=negative, score_floor=floor, spacing_s=spacing, cap_per_min=cap)
        ident = config_id(spec)
        assert ident not in result
        result[ident] = spec
    assert len(result) == cfg['expected_configurations'] == 4036
    return result


class LocalProfiles(ContentProfiles):
    def __init__(self, archive, cfg):
        super().__init__(archive, dict(cfg, representations=['legacy4', 'fixed4', 'assignment4', 'nearest4']))
        mapping = cfg['local_content_profiles']
        assert mapping == {name: name for name in ['center4', 'top4', 'contrast4']}
        folder = HERE / 'feature_sets' / cfg['local_content_feature_set']
        guard = json.loads((folder/'publication_validation.json').read_text(encoding='utf-8'))
        assert guard['status'] == 'passed' and guard['completed_detector_benchmark'] is False
        assert all(sha(folder/name) == value for name, value in guard['hashes'].items())
        records = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
        assert set(records) == set(self.times)
        controls = 0
        for vid, record in records.items():
            assert sha(ROOT/record['source']) == record['sha256']
            with np.load(ROOT/record['source']) as arrays:
                np.testing.assert_array_equal(arrays['times'], self.times[vid])
                for window in [2, 4]:
                    np.testing.assert_array_equal(arrays[f'fixed4_w{window}'].astype(np.float64), self.data[vid, 'fixed4', window])
                    controls += 1
                for target, original in mapping.items():
                    for window in [2, 4]:
                        values = arrays[f'{original}_w{window}'].astype(np.float64)
                        assert values.shape == (len(self.times[vid]), 68)
                        self.data[vid, target, window] = values
        assert controls == 64
        for key in list(self.data):
            if key[1] == 'nearest4':
                del self.data[key]
        source = HERE / 'runs' / cfg['endpoint_curve_source_run']
        protocol = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
        assert json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
        assert protocol['inputs'] == archive.protocol['inputs'] and protocol['fold_by_video'] == archive.protocol['fold_by_video']
        assert json.loads((source/'activity_exemplar_banks.json').read_text(encoding='utf-8')) == self.bank_records
        assert json.loads((source/'reference_pools.json').read_text(encoding='utf-8')) == self.reference_records
        path = source/'directed_score_curves.jsonl.gz'
        relative = path.relative_to(ROOT).as_posix()
        blob = subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT, text=True).strip()
        assert blob == subprocess.check_output(['git', 'hash-object', '--no-filters', relative], cwd=ROOT, text=True).strip()
        checked = 0
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                if row['representation'] not in ['legacy4', 'fixed4', 'assignment4']:
                    continue
                key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
                value = dict(native=np.asarray(row['native_scores']), candidate=np.asarray(row['candidate_scores']), neutral_frames=row['neutral_frames'])
                if key in self.curves:
                    np.testing.assert_array_equal(self.curves[key]['native'], value['native'])
                    np.testing.assert_array_equal(self.curves[key]['candidate'], value['candidate'])
                    assert self.curves[key]['neutral_frames'] == value['neutral_frames']
                else:
                    self.curves[key] = value
                checked += 1
        assert checked == len(self.curves) == 1536
        self.receipt.update(representations=cfg['representations'], local_feature_set=folder.name, local_records=records,
            local_cache_hashes={name: sha(folder/name) for name in [*guard['hashes'], 'publication_validation.json']},
            dimensions=68, local_content_profiles=mapping, local_fixed_profile_arrays_exact=controls,
            local_scope='Same cropped frozen DINO tiles. Fixed center4,largest4 same-position costs,positive center-minus-outer12. These are contextual descriptor pools,not verified pan/object masks. Same motifs and group-excluded banks;no new encoder or head training.',
            endpoint_curve_source_run=source.name, endpoint_source_git_blob=blob,
            endpoint_source_hashes={name: sha(source/name) for name in ['protocol.json', 'publication_validation.json', 'activity_exemplar_banks.json', 'reference_pools.json', 'directed_score_curves.jsonl.gz']})
