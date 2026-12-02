"""Rebuild all retrieved source-group rankings with scalar cosine formulas."""
from collections import defaultdict
import json
import math
from search import HERE, sha


def scalar_unit(values):
    norm = math.sqrt(math.fsum(float(v)*float(v) for v in values))
    assert norm > 1e-12
    return [float(v)/norm for v in values]


def verify_reference_sets(models):
    folder = HERE/'diagnostics'/models.receipt['retrieval_diagnostic']
    assert all(sha(folder/n) == h for n, h in models.receipt['retrieval_source_hashes'].items())
    vectors = json.loads((folder/'signatures.json').read_text(encoding='utf-8'))
    vectors = {name: {vid: scalar_unit(v) for vid, v in records.items()} for name, records in vectors.items()}
    definitions = {'clip3': ({'clip': 1.}, 3), 'dino3': ({'dino_mean': 1.}, 3),
                   'mix1': ({'clip': .5, 'dino_mean': .5}, 1),
                   'mix3': ({'clip': .5, 'dino_mean': .5}, 3),
                   'mix7': ({'clip': .5, 'dino_mean': .5}, 7)}
    items = {r['id']: r for r in models.archive.protocol['inputs']}
    folds = models.archive.protocol['fold_by_video']
    seen = set()
    maximum = 0.
    for record in models.retrieval_records:
        fold, vid, method = record['outer_fold'], record['query_video'], record['method']
        key = fold, vid, method
        assert key not in seen
        seen.add(key)
        refs = sorted(r for r in items if folds[r] != fold and items[r]['source_group'] != items[vid]['source_group'])
        assert sorted(record['eligible_reference_videos']) == refs
        groups = defaultdict(list)
        for ref in refs:
            groups[items[ref]['source_group']].append(ref)
        weights, k = definitions[method]
        ranking = []
        for group in sorted(groups):
            members = sorted(groups[group])
            similarity = 0.
            for name, weight in weights.items():
                dimension = len(vectors[name][vid])
                centroid = scalar_unit([math.fsum(vectors[name][ref][j] for ref in members)/len(members)
                                        for j in range(dimension)])
                similarity += weight*math.fsum(a*b for a, b in zip(vectors[name][vid], centroid))
            ranking.append(dict(source_group=group, reference_videos=members, similarity=similarity))
        ranking.sort(key=lambda r: (-r['similarity'], r['source_group']))
        assert len(ranking) >= k and not record['fewer_groups_than_requested']
        assert record['available_groups'] == len(ranking) and record['requested_groups'] == k
        assert [r['source_group'] for r in ranking] == [r['source_group'] for r in record['ranking']]
        for actual, expected in zip(record['ranking'], ranking):
            assert actual['reference_videos'] == expected['reference_videos']
            error = abs(actual['similarity']-expected['similarity'])
            assert error <= 1e-12
            maximum = max(maximum, error)
        selected = [ref for row in ranking[:k] for ref in row['reference_videos']]
        assert selected == record['reference_videos'] == models.retrieval_subsets[key]
        assert record['selected_groups'] == [r['source_group'] for r in ranking[:k]]
    assert seen == {(fold, vid, method) for fold in range(4) for vid in items for method in definitions}
    return dict(status='passed', reference_subsets_checked=640,
                maximum_scalar_cosine_error=maximum, query_label_fields_used=False,
                scope='All group centroids,rankings and chosen subsets independently rebuilt from committed whole-video signatures. Original per-frame signature construction is the SHA-bound prior diagnostic,not repeated here.')
