"""Four label-blind heldout saved-score panels; arithmetic preparation only."""
import gzip
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump, table
from query_score_archive import QueryScoreArchive
from local_score_prominence import local_score_prominence
from probe_local_score_prominence_math import scalar
from multiscale_fusion_sources import source_names


def main():
    out = HERE/'diagnostics/20261021_local_score_prominence_real_v1'
    assert not out.exists()
    names = source_names('probe_local_score_prominence_real.py', 'LOCAL_SCORE_PROMINENCE_REAL_PROTOCOL.md', 'LOCAL_SCORE_PROMINENCE_PROTOCOL.md')
    for n in names:
        relative = (HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip()
    sources = {n: sha(HERE/n) for n in names}
    root = HERE/'runs/20261021_wave59_gated_appearance32'
    publication = json.loads((root/'publication_validation.json').read_text(encoding='utf-8'))
    assert publication['status'] == 'passed'
    inputs = {}
    for n in ['protocol.json', 'gated_appearance_curves.jsonl.gz', 'gated_appearance_curve_validation.json']:
        inputs[n] = sha(root/n)
        assert inputs[n] == publication['artifact_hashes'][n]
    protocol = json.loads((root/'protocol.json').read_text(encoding='utf-8'))
    archive = QueryScoreArchive(protocol['config']['score_archive_run'])
    assert archive.receipt == protocol['score_archive']
    folds = protocol['fold_by_video']
    chosen = {(fold, min((v for v in folds if folds[v] == fold), key=lambda v: (len(archive.anchors[fold, v]), v))) for fold in range(4)}
    assert len(chosen) == 4
    durations = {x['id']: x['duration_s'] for x in protocol['inputs']}
    math_receipt = HERE/'diagnostics/20261021_local_score_prominence_math_v1/receipt.json'
    assert json.loads(math_receipt.read_text(encoding='utf-8'))['status'] == 'passed_mathematical_preparation_only'
    rows = []
    arrays = coordinates = 0
    maximum = 0.
    import hashlib
    array_sha = lambda a: hashlib.sha256(np.asarray(a, dtype='<f8').tobytes()).hexdigest()
    with gzip.open(root/'gated_appearance_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            record = json.loads(line)
            pair = record['outer_fold'], record['video_id']
            if pair not in chosen:
                continue
            times = archive.anchors[pair]
            for modes, values in sorted(record['scores'].items()):
                raw = np.asarray(values, dtype=float)
                assert raw.shape == times.shape
                arrays += 1
                for radius in [2., 5., 10.]:
                    actual = local_score_prominence(times, raw, durations[pair[1]], radius)
                    expected = scalar(times.tolist(), raw.tolist(), durations[pair[1]], radius)
                    error = max(float(np.max(np.abs(a-z))) for a, z in zip(actual, expected))
                    assert error <= 1e-12
                    coordinates += len(times)
                    maximum = max(maximum, error)
                    rows.append(dict(fold=pair[0], video_id=pair[1], view=record['view'], half_width_s=record['half_width_s'], modes=modes,
                                     radius_s=radius, anchors=len(times), anchors_sha256=array_sha(times), raw_score_sha256=array_sha(raw),
                                     transformed_sha256=array_sha(actual[0]), baseline_sha256=array_sha(actual[1]), deviation_sha256=array_sha(actual[2]), maximum_error=error))
    assert arrays == 384 and len(rows) == 1152
    assert len({(r['fold'], r['video_id'], r['view'], r['half_width_s'], r['modes'], r['radius_s']) for r in rows}) == len(rows)
    assert all(sha(HERE/n) == h for n, h in sources.items())
    assert all(sha(root/n) == h for n, h in inputs.items())
    out.mkdir()
    table(out/'checks.csv', rows)
    dump(out/'receipt.json', dict(status='passed_real_saved_score_pilot_preparation_only',
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes=sources, source_publication_sha256=sha(root/'publication_validation.json'), source_input_hashes=inputs,
         score_archive_receipt=archive.receipt, mathematical_receipt_sha256=sha(math_receipt),
         selected_queries=[dict(fold=f, video_id=v, anchors=len(archive.anchors[f, v])) for f, v in sorted(chosen)],
         selection='Minimum anchor count,then video ID,among actual heldout queries in each original fold;no GT values used.',
         saved_input_score_arrays=arrays, transformed_score_arrays=len(rows), output_arrays_checked=3*len(rows),
         score_coordinates_checked=coordinates, all_output_coordinates_checked=3*coordinates, maximum_scalar_error=maximum,
         output_hashes={'checks.csv': sha(out/'checks.csv')}, detector_benchmark=False, detector_metrics_computed=False,
         new_encoder_forwards=0, new_trainable_heads=0, paid_calls=0,
         scope='Complete scalar arithmetic check on four predeclared-by-rule heldout panels,not all128panels. Published source scores reused;no new feature/distance audit,decoder selection or boundary matching.'))
    print(json.dumps(dict(status='passed_real_saved_score_pilot_preparation_only', queries=4, input_arrays=arrays, transformed_arrays=len(rows), score_coordinates=coordinates, maximum_error=maximum)), flush=True)


if __name__ == '__main__':
    main()
