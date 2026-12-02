"""Full independent scalar W61 score transform audit; no new distance inference."""
import argparse
import gzip
import hashlib
import itertools
import json
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from multiscale_fusion_saved_model import SavedMultiscaleFusionBoundaries
from local_prominence_reference import independent_transform
from multiscale_fusion_sources import source_names


def main(run):
    root = HERE/'runs'/run
    target = root/'local_prominence_curve_validation.json'
    assert not target.exists()
    protocol = json.loads((root/'protocol.json').read_text(encoding='utf-8'))
    cfg = protocol['config']
    source = HERE/'runs'/cfg['source_run']
    source_protocol = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    publication = json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))
    validation = json.loads((root/'validation.json').read_text(encoding='utf-8'))
    assert validation['status'] == 'passed' and (validation['conditions'], validation['configurations']) == (311680, 9740)
    assert publication['status'] == 'passed' and cfg['score_archive_run'] == source_protocol['score_archive']['source_run']
    assert sha(HERE/protocol['config_file']) == protocol['config_sha256']
    assert all(v for k, v in validation.items() if k.endswith('_unchanged'))
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    assert protocol['content_features']['source_publication_sha256'] == sha(source/'publication_validation.json')
    for name, digest in protocol['content_features']['source_hashes'].items():
        assert sha(source/name) == digest == publication['artifact_hashes'][name]
    archive = QueryScoreArchive(cfg['score_archive_run'])
    base = SavedMultiscaleFusionBoundaries(archive, source_protocol['config'], source)
    assert base.receipt == protocol['content_features']['frozen_score_inputs']
    assert archive.protocol['inputs'] == protocol['inputs'] and archive.protocol['fold_by_video'] == protocol['fold_by_video']
    for field, digest in protocol['content_features']['preparation_receipt_hashes'].items():
        assert sha(HERE/'diagnostics'/cfg[field]/'receipt.json') == digest
    durations = {x['id']: x['duration_s'] for x in protocol['inputs']}
    methods = ['rank5', 'prominence2', 'prominence5', 'prominence10']
    seen, array_keys = set(), set()
    counts = {m: dict(arrays=0, coordinates=0, maximum_error=0.) for m in methods}
    arrays = coordinates = 0
    maximum = 0.
    with gzip.open(root/'local_prominence_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            f, vid, raw, form, operator, method = (row[k] for k in ['outer_fold', 'video_id', 'raw_view', 'form', 'operator', 'method'])
            record_key = f, vid, raw, form, operator, method
            assert record_key not in seen and method in methods
            seen.add(record_key)
            anchors = archive.anchors[f, vid]
            assert row['anchors_sha256'] == hashlib.sha256(np.asarray(anchors, dtype='<f8').tobytes()).hexdigest()
            assert set(row['scores']) == {'exact/uniform', 'exact/proposals', 'augmented/uniform', 'augmented/proposals'}
            for pm, nm in itertools.product(['exact', 'augmented'], ['uniform', 'proposals']):
                source_key = f, vid, raw, form, operator, pm, nm
                array_key = source_key+(method,)
                assert array_key not in array_keys
                array_keys.add(array_key)
                actual = np.asarray(row['scores'][pm+'/'+nm], dtype=float)
                assert actual.shape == anchors.shape and np.isfinite(actual).all() and np.all((actual >= 0) & (actual <= 1))
                expected = independent_transform(anchors, base.fused[source_key], durations[vid], method)
                error = float(np.max(np.abs(actual-expected)))
                assert error <= (0 if method == 'rank5' else 1e-12)
                maximum = max(maximum, error)
                arrays += 1
                coordinates += len(actual)
                counts[method]['arrays'] += 1
                counts[method]['coordinates'] += len(actual)
                counts[method]['maximum_error'] = max(counts[method]['maximum_error'], error)
            if len(seen) % 384 == 0:
                print(json.dumps(dict(event='local_prominence_curve_audit_progress', records=len(seen), arrays=arrays)), flush=True)
    expected_records = set(itertools.product(range(4), sorted(durations), cfg['raw_views'], cfg['forms'], cfg['operators'], methods))
    expected_arrays = {key+(m,) for key in base.fused for m in methods}
    upstream = json.loads((source/'multiscale_fusion_curve_validation.json').read_text(encoding='utf-8'))
    assert seen == expected_records and len(seen) == 9216
    assert array_keys == expected_arrays and arrays == 36864
    assert coordinates == 4*upstream['coordinates_recomputed'] == 7923744
    assert all(x['arrays'] == 9216 for x in counts.values())
    names = source_names('verify_local_prominence_curves.py', 'config_local_prominence_search.json', 'LOCAL_PROMINENCE_SEARCH_PROTOCOL.md', 'LOCAL_PROMINENCE_RECOVERY_V2.md')
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    proof = dict(status='passed', curves_checked=len(seen), full_arrays_recomputed=arrays, aligned_panels_checked=128,
        coordinates_recomputed=coordinates, maximum_scalar_error=maximum, per_method=counts,
        input_hashes={n: sha(root/n) for n in ['protocol.json', 'validation.json', 'local_prominence_curves.jsonl.gz']},
        source_input_hashes={n: sha(source/n) for n in ['publication_validation.json', 'protocol.json', 'multiscale_fusion_curves.jsonl.gz', 'multiscale_fusion_curve_validation.json']},
        preparation_receipt_hashes=protocol['content_features']['preparation_receipt_hashes'], source_hashes={n: sha(HERE/n) for n in names}, paid_calls=0,
        scope='All128fold/query panels and36864derived score arrays independently reconstructed by scalar interval integration/quantiles or scalar legacy4fps interpolation/rank counting. Raw9216arrays reused from fully verified W60;not a new upstream distance/encoder audit or independent final evaluation.')
    dump(target, proof)
    print(json.dumps({k: v for k, v in proof.items() if k not in ['input_hashes', 'source_input_hashes', 'source_hashes']}), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run')
    main(p.parse_args().run)
