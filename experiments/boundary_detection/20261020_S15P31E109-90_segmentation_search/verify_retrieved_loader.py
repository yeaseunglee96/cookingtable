"""Load the actual W50 adapter and independently check its fixed input links."""
import argparse
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import subprocess
import time
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from retrieved_profile_model import RetrievedProfiles, configurations
from verify_regional_joint_vectors import verify_vectors
from verify_retrieved_reference_sets import verify_reference_sets


def main(output):
    out = HERE/'diagnostics'/output
    out.mkdir(exist_ok=False)
    start = time.perf_counter()
    cfgfile = HERE/'config_retrieved_profiles.json'
    cfg = json.loads(cfgfile.read_text(encoding='utf-8'))
    archive = QueryScoreArchive(cfg['score_archive_run'])
    models = RetrievedProfiles(archive, cfg)
    vectors = verify_vectors(models)
    retrieval = verify_reference_sets(models)
    configs = configurations(cfg)
    old = json.loads((HERE/'runs/20261020_wave42_joint_profiles32/configurations.json').read_text(encoding='utf-8'))['configs']
    shared = {k: v for k, v in old.items() if v.get('representation') == 'joint75' or v['family'] == 'inherited'}
    assert len(shared) == 676 and {k: configs[k] for k in shared} == shared
    assert len(configs) == 4036 and len(models.bank_records) == 512 and len(models.reference_records) == 128
    expected = set(itertools.product(range(4), models.times, ['joint75'], [2, 4], ['uniform', 'proposals']))
    assert set(models.curves) == expected and len(expected) == 512
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in archive.protocol['inputs'])
    paths = ['retrieved_profile_model.py', 'video_reference_retrieval.py', 'verify_retrieved_reference_sets.py',
             'verify_regional_joint_vectors.py', 'verify_retrieved_loader.py', 'config_retrieved_profiles.json']
    result = dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in paths}, configurations=4036, exact_old_configuration_specs=676,
        original_joint75_cached_curve_keys=512, exemplar_banks=512, full_excluded_reference_pools=128,
        joint_vector_validation=vectors, retrieved_reference_validation=retrieval,
        content_receipt=models.receipt, labels_unchanged=True, elapsed_seconds=time.perf_counter()-start,
        new_profile_curve_computations=0, new_predictions=0, new_model_forwards=0, paid_calls=0,
        scope='Actual adapter source/cache links,all256 joint transforms,all640 scalar retrieval rankings and old676 configuration identities. No new native score curves,segmentation,F1/IoU or performance claim.')
    dump(out/'validation.json', result)
    (out/'README.md').write_text('# W50 실제 참조 검색 어댑터 연결 검증\n\n기존 특징·곡선과 검색 결과를 실제 어댑터에서 불러와 검산했다. 256결합 배열·640참조 순위·676기존 설정이 일치한다. 새 곡선·경계·F1/IoU를 계산하지 않은 준비 단계다.\n\n[검증](validation.json).\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in ['content_receipt', 'source_hashes']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='20261020_retrieved_loader_v1')
    main(parser.parse_args().output)
