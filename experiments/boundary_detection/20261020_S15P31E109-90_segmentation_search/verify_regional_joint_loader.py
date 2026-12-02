"""Independent direct-array/source replay of the actual local-profile loader."""
import gzip
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from regional_joint_profile_model import RegionalJointProfiles
from verify_regional_joint_vectors import verify_vectors


def main():
    out = HERE/'diagnostics/20261020_regional_joint_loader_v1'
    assert not out.exists()
    cfgpath = HERE/'config_regional_joint_profiles.json'
    cfg = json.loads(cfgpath.read_text(encoding='utf-8'))
    started = time.perf_counter()
    archive = QueryScoreArchive(cfg['score_archive_run'])
    models = RegionalJointProfiles(archive, cfg)
    vectors = verify_vectors(models)
    cache_names = dict(legacy4=cfg['legacy_feature_set'], fixed4=cfg['content_feature_set'],
                      assignment4=cfg['content_feature_set'], **{k: cfg['local_content_feature_set'] for k in ['center4', 'top4', 'contrast4']})
    records = {name: json.loads((HERE/'feature_sets'/name/'receipts.json').read_text(encoding='utf-8')) for name in set(cache_names.values())}
    count = 0
    for rep, folder in cache_names.items():
        for vid, record in records[folder].items():
            assert sha(ROOT/record['source']) == record['sha256']
            with np.load(ROOT/record['source']) as arrays:
                np.testing.assert_array_equal(models.times[vid], arrays['times'])
                for window in [2, 4]:
                    key = f'profile_w{window}' if rep == 'legacy4' else f'{rep}_w{window}'
                    np.testing.assert_array_equal(models.data[vid, rep, window], arrays[key].astype(np.float64))
                    count += 1
    assert count == 384 and len(models.data) == 640 and models.receipt['local_fixed_profile_arrays_exact'] == 64
    path = HERE/'runs'/cfg['joint_endpoint_curve_source_run']/'directed_score_curves.jsonl.gz'
    curves = 0
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['representation'] not in ['legacy4', 'assignment4', 'joint75']:
                continue
            key = row['outer_fold'], row['video_id'], row['representation'], row['profile_window_s'], row['negative_mode']
            np.testing.assert_array_equal(models.curves[key]['native'], row['native_scores'])
            np.testing.assert_array_equal(models.curves[key]['candidate'], row['candidate_scores'])
            assert models.curves[key]['neutral_frames'] == row['neutral_frames']
            curves += 1
    assert curves == len(models.curves) == 1536
    out.mkdir()
    receipt = dict(status='loader_integration_passed_not_detector_benchmark',
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in ['verify_regional_joint_loader.py', 'regional_joint_profile_model.py', 'local_profile_model.py', 'joint_profile_model.py', 'verify_regional_joint_vectors.py', 'content_profile_model.py', 'query_score_archive.py', 'config_regional_joint_profiles.json']},
        videos=32, profile_arrays_exact=384, loaded_data_arrays=640, joint_vector_validation=vectors, inherited_fixed_profile_arrays_exact=64,
        old_endpoint_curves_exact=1536, bank_records=len(models.bank_records), reference_pools=len(models.reference_records),
        elapsed_seconds=time.perf_counter()-started, model_receipt=models.receipt,
        scope='Actual loader outputs match every direct source array;old endpoint curves replay exact. No new score query,prediction,parameter selection,decoder,encoder or human review.',
        completed_detector_benchmark=False, new_model_forwards=0, new_decoded_frames=0, paid_calls=0)
    dump(out/'validation.json', receipt)
    print(json.dumps({k: v for k, v in receipt.items() if k != 'model_receipt'}), flush=True)


if __name__ == '__main__':
    main()
