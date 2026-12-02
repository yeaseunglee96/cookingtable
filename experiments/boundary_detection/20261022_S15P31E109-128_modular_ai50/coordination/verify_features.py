"""Independent full-cache verification and effective supervised-pool recount."""
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    ready = read(BASE/'data/READY.json')
    for key, path in [('dataset_sha256','data/dataset.json'),
                      ('feature_manifest_sha256','features/manifest.json'),
                      ('extractor_config_sha256','features/extractor.json'),
                      ('final_validation_sha256','data/final_validation.json')]:
        assert ready[key] == sha(BASE/path), key
    dataset = read(BASE/'data/dataset.json')
    manifest = read(BASE/'features/manifest.json')
    cfg = read(BASE/'features/extractor.json')
    assert cfg['code_sha256'] == sha(BASE/'extract_features.py')
    assert cfg['prepare_code_sha256'] == sha(BASE/'prepare_data.py')
    assert ready['clips'] == manifest['clips'] == len(dataset['videos']) == 65
    samples, effective, per_clip, totals = 0, [], [], {}
    for m in dataset['videos']:
        path = BASE/m['feature_path']
        receipt = read(path.with_suffix('.json'))
        entry = manifest['feature_manifest'][m['id']]
        actual_sha = sha(path)
        assert actual_sha == m['feature_sha256'] == receipt['npz_sha256'] == entry['npz_sha256']
        assert receipt['fingerprint'] == entry['fingerprint'] == m['feature_fingerprint']
        assert receipt['fingerprint_inputs']['extractor'] == cfg
        with np.load(path, allow_pickle=False) as z:
            assert set(z.files) == {'timestamps_s','embedding','difference','embedding_valid',
                                   'difference_valid','support_intervals_s','fingerprint'}
            assert str(z['fingerprint'].item()) == receipt['fingerprint']
            t = z['timestamps_s']
            support = z['support_intervals_s']
            assert t.dtype == np.float64 and t.ndim == 1 and np.isfinite(t).all()
            assert len(t) == receipt['samples'] == entry['samples'] == m['sample_count']
            assert np.all(np.diff(t) > 0) and t[0]>=0 and t[-1]<m['duration_s']+.1
            assert len(np.unique(np.floor(t+1e-6))) == len(t)
            assert support.shape == (len(t),2) and support.dtype == np.float64
            np.testing.assert_array_equal(support[:,1],t)
            np.testing.assert_array_equal(support[:,0],np.r_[t[0],t[:-1]])
            valid = np.zeros(len(t),bool)
            # Current full-coverage labels allow this independent union-by-point check.
            segments = sorted(m['segments'],key=lambda s:s['start_s'])
            assert abs(segments[0]['start_s'])<.001 and abs(segments[-1]['end_s']-m['duration_s'])<.001
            assert all(abs(a['end_s']-b['start_s'])<.001 for a,b in zip(segments,segments[1:]))
            valid |= (support[:,0]>=segments[0]['start_s']) & (support[:,1]<=segments[-1]['end_s'])
            for a,b in m['unknown_intervals_closed_s']:
                valid &= ~((support[:,0]<=b)&(support[:,1]>=a))
            counts = {}
            for key,dim in [('embedding',576),('difference',45)]:
                assert z[key].shape==(len(t),dim) and z[key].dtype==np.float32 and np.isfinite(z[key]).all()
                observed = z[key+'_valid']
                assert observed.shape==(len(t),) and observed.dtype==bool
                counts[key] = int((valid&observed).sum())
            assert z['embedding_valid'].all() and not z['difference_valid'][0] and z['difference_valid'][1:].all()
            counts['fusion'] = int((valid&(z['embedding_valid']|z['difference_valid'])).sum())
            if m['split']=='train' and min(counts.values())>0:
                effective.append(m)
            total = totals.setdefault(m['split'],{'clips':0,'samples':0})
            total['clips'] += 1
            total['samples'] += len(t)
            per_clip.append({'id':m['id'],'split':m['split'],'samples':len(t),'supervised_samples':counts})
            samples += len(t)
    assert samples == ready['samples'] == manifest['samples'] == 21268
    prereg = read(BASE/'runs/ai50_fixed400_v1/preregistered.json')
    pool = prereg['loss_sampling_pool']
    assert set(pool['eligible_clip_ids']) == {v['id'] for v in effective}
    assert pool['eligible_clip_count'] == len(effective) == 41
    assert pool['eligible_original_count'] == len({v['original_sha256'] for v in effective}) == 29
    for row in per_clip:
        if row['split']=='train':
            assert row['supervised_samples'] == pool['supervised_samples_per_clip'][row['id']]
    report = dict(result='PASS',clips=65,observations=samples,splits=totals,
                  independently_verified=['READY/manifest/dataset/config hashes',
                  'every NPZ SHA and receipt fingerprint', 'no label arrays in raw cache',
                  'dimensions/dtypes/finite values', 'actual PTS bucket uniqueness and support',
                  'preserved closed masks', 'effective common TRAIN pool matches preregistration'],
                  eligible_train_clips=41,eligible_train_originals=29,
                  eligible_train_loss_samples=pool['eligible_sample_counts'],per_clip=per_clip,
                  limitations='Does not re-decode media or verify that AI labels describe actual actions correctly')
    (HERE/'feature_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='per_clip'},indent=2))


if __name__=='__main__':
    main()
