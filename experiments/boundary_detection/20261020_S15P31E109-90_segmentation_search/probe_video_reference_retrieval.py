"""Audit cached whole-video retrieval,without producing boundaries or scores."""
from collections import defaultdict
from datetime import datetime, timezone
import argparse
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump
from video_reference_retrieval import METHODS, video_signature, choose_references


def scalar_unit(values):
    norm = math.sqrt(math.fsum(float(x)*float(x) for x in values))
    assert norm > 1e-12
    return [float(x)/norm for x in values]


def main(output):
    folder = HERE/'diagnostics'/output
    folder.mkdir(exist_ok=False)
    start = time.perf_counter()
    cohort = HERE/'runs/20261020_wave36_query_calibration32'
    feature = HERE/'feature_sets/20261020_local_clip_dino_2fps'
    protocol = json.loads((cohort/'protocol.json').read_text(encoding='utf-8'))
    items = protocol['inputs']
    pools = json.loads((cohort/'reference_pools.json').read_text(encoding='utf-8'))
    receipts = json.loads((feature/'receipts.json').read_text(encoding='utf-8'))
    assert json.loads((feature/'validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    assert len(items) == len(receipts) == 32 and len(pools) == 128
    assert {r['id'] for r in items} == set(receipts)
    sources = {str((p/n).relative_to(HERE)).replace('\\', '/'): sha(p/n)
               for p, names in [(cohort, ['protocol.json', 'reference_pools.json', 'publication_validation.json']),
                                (feature, ['protocol.json', 'receipts.json', 'validation.json'])] for n in names}
    spec = dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        execution_source_sha256=sha(Path(__file__)), dependencies={'video_reference_retrieval.py': sha(HERE/'video_reference_retrieval.py')},
        sources=sources, feature_receipts=receipts, methods=METHODS,
        cohort_run=cohort.name, inputs=items, fold_by_video=protocol['fold_by_video'],
        scope='Whole-video retrieval connections only. Cached signatures and source-excluded group ranking;no segmentation evaluation,new model or paid call.')
    dump(folder/'protocol.json', spec)
    signatures = {name: {} for name in ['clip', 'dino_mean']}
    scalar_signatures = {name: {} for name in signatures}
    maximum_signature_error = 0.
    frames = 0
    for item in items:
        vid = item['id']
        record = receipts[vid]
        assert sha(ROOT/record['source']) == record['sha256']
        with np.load(ROOT/record['source']) as arrays:
            times = arrays['times']
            assert len(times) == record['samples']
            np.testing.assert_array_equal(times, np.arange(len(times))/2)
            for name, dimensions in [('clip', 512), ('dino_mean', 768)]:
                x = arrays[name].astype(np.float64)
                assert x.shape == (len(times), dimensions)
                vector = video_signature(x)
                frame_norms = [math.sqrt(math.fsum(float(v)*float(v) for v in row)) for row in x]
                scalar_mean = [math.fsum(float(x[i, j])/frame_norms[i] for i in range(len(x)))/len(x)
                               for j in range(dimensions)]
                independent = scalar_unit(scalar_mean)
                error = float(np.max(abs(vector-independent)))
                assert error <= 1e-12
                maximum_signature_error = max(maximum_signature_error, error)
                signatures[name][vid] = vector
                scalar_signatures[name][vid] = independent
        frames += len(times)
    assert frames == 17762
    dump(folder/'signatures.json', {name: {vid: vector.tolist() for vid, vector in values.items()}
                                   for name, values in signatures.items()})
    groups = {r['id']: r['source_group'] for r in items}
    folds = protocol['fold_by_video']
    rows = []
    maximum_cosine_error = 0.
    for pool in pools:
        fold, query, refs = pool['outer_fold'], pool['query_video'], pool['reference_videos']
        expected = sorted(r['id'] for r in items if folds[r['id']] != fold and groups[r['id']] != groups[query])
        assert sorted(refs) == expected
        bygroup = defaultdict(list)
        for ref in refs:
            bygroup[groups[ref]].append(ref)
        cosine = {}
        for group, members in bygroup.items():
            members = sorted(members)
            for name in signatures:
                vectors = [scalar_signatures[name][ref] for ref in members]
                centroid = scalar_unit([math.fsum(v[j] for v in vectors)/len(vectors) for j in range(len(vectors[0]))])
                cosine[name, group] = math.fsum(a*b for a, b in zip(scalar_signatures[name][query], centroid))
        for method, (weights, k) in METHODS.items():
            result = choose_references(query, refs, groups, signatures, method)
            scalar_rows = [dict(source_group=g, similarity=math.fsum(w*cosine[n, g] for n, w in weights.items()),
                                reference_videos=sorted(bygroup[g])) for g in bygroup]
            scalar_rows.sort(key=lambda r: (-r['similarity'], r['source_group']))
            assert [r['source_group'] for r in scalar_rows] == [r['source_group'] for r in result['ranking']]
            for actual, independent in zip(result['ranking'], scalar_rows):
                error = abs(actual['similarity']-independent['similarity'])
                assert error <= 1e-12
                maximum_cosine_error = max(maximum_cosine_error, error)
            selected = [ref for r in scalar_rows[:k] for ref in r['reference_videos']]
            assert selected == result['reference_videos'] and not result['fewer_groups_than_requested']
            assert all(folds[ref] != fold and groups[ref] != groups[query] for ref in selected)
            rows.append(dict(outer_fold=fold, eligible_reference_videos=refs, **result))
    assert len(rows) == 640
    dump(folder/'reference_subsets.json', rows)
    assert all(sha(HERE/n) == h for n, h in sources.items())
    assert sha(Path(__file__)) == spec['execution_source_sha256']
    assert all(sha(HERE/n) == h for n, h in spec['dependencies'].items())
    assert all(sha(ROOT/r['source']) == r['sha256'] for r in receipts.values())
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items)
    result = dict(status='passed', videos=32, visual_signatures=64, cached_frames_read=frames,
        excluded_query_pools_checked=128, reference_selections_checked=640,
        source_group_count_min=min(r['available_groups'] for r in rows),
        source_group_count_max=max(r['available_groups'] for r in rows),
        selected_video_count_min=min(len(r['reference_videos']) for r in rows),
        selected_video_count_max=max(len(r['reference_videos']) for r in rows),
        maximum_signature_error=maximum_signature_error, maximum_cosine_error=maximum_cosine_error,
        all_pool_exclusions_passed=True, all_scalar_rankings_and_subsets_exact=True,
        source_hashes_unchanged=True, labels_unchanged=True, output_hashes={n: sha(folder/n)
            for n in ['protocol.json', 'signatures.json', 'reference_subsets.json']},
        elapsed_seconds=time.perf_counter()-start, new_model_forwards=0, paid_calls=0,
        new_decoded_frames=0, new_predictions=0,
        scope='Full cached-frame scalar signature and eligible-group scalar cosine/subset checks;no F1,IoU,semantic correctness or improvement claim.')
    dump(folder/'validation.json', result)
    lines = ['# 영상 단위 참조 검색 연결 검증', '',
             '기존 32편의 CLIP·DINO 캐시에서 영상 벡터64개와 참조 선택640개를 만들고 독립 scalar 계산으로 확인했다. 새 경계나 F1·IoU를 계산하지 않은 준비 단계다.', '',
             f"허용 원본 그룹은 {result['source_group_count_min']}~{result['source_group_count_max']}개이며 선택된 영상은 {result['selected_video_count_min']}~{result['selected_video_count_max']}개다. 모든 쿼리에서 요구한1/3/7개 그룹이 있어 부족한 풀 대체는 없었다.", '',
             '검색은 사람 정답·작성자·요리명을 쓰지 않는다. 전체 영상 특징을 평균하므로 미래 정보를 사용하는 오프라인 방법이다. 원래 W47 계산을 재시작하지 않는다. 실제 구간 분할 성능은 다음 동등 격자 벤치에서 확인해야 한다.', '',
             '[검증](validation.json),[서명](signatures.json),[참조 선택](reference_subsets.json),[실행 명세](protocol.json).']
    (folder/'README.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='20261020_video_reference_retrieval_v1')
    main(parser.parse_args().output)
