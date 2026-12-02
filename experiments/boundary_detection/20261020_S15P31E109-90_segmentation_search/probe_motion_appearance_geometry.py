"""Independently raster-check spatial coupling;no motion-cache or detector use."""
import json
from pathlib import Path
import subprocess
import numpy as np
from motion_appearance_geometry import overlap_matrix, gate_projected_tiles
from search import HERE, ROOT, sha, dump


def raster_matrix(g):
    side = g['side'];samples = (np.arange(side*4)+.5)/4
    xx, yy = np.meshgrid(samples, samples)
    valid = ((xx >= g['left']) & (xx < g['left']+g['resized_width']) &
             (yy >= g['top']) & (yy < g['top']+g['resized_height']))
    row = (yy[valid]*4/side).astype(int)*4+(xx[valid]*4/side).astype(int)
    col = ((yy[valid]-g['top'])*4/g['resized_height']).astype(int)*4
    col += ((xx[valid]-g['left'])*4/g['resized_width']).astype(int)
    counts = np.bincount(row*16+col, minlength=256).reshape(16, 16)
    return counts/(side**2)


def main():
    folder = HERE/'feature_sets/20261020_dino_projected_set_states_v1'
    publication_path = folder/'publication_validation.json'
    publication = json.loads(publication_path.read_text(encoding='utf-8'))
    assert publication['status'] == 'passed'
    protocol_path = folder/'protocol.json'
    assert publication['hashes']['protocol.json'] == sha(protocol_path)
    protocol = json.loads(protocol_path.read_text(encoding='utf-8'))
    records = protocol['source_records'];assert len(records) == 32
    output = HERE/'diagnostics/20261021_motion_appearance_geometry_v1';output.mkdir(exist_ok=False)
    rng = np.random.default_rng(90);rows = []
    for vid, record in sorted(records.items()):
        g = record['geometry'];actual = overlap_matrix(g);expected = raster_matrix(g)
        assert actual.shape == (16, 16) and np.all(actual >= 0)
        np.testing.assert_allclose(actual, expected, atol=1e-12, rtol=0)
        np.testing.assert_allclose(actual.sum(), 16*g['resized_width']*g['resized_height']/g['side']**2, atol=1e-12, rtol=0)
        appearance = rng.normal(size=(3, 16, 32));activity = rng.uniform(size=(3, 16))
        gates = gate_projected_tiles(appearance, activity, g)
        independent_active = appearance*(activity@expected.T)[:, :, None]/4
        independent_content = appearance*expected.sum(axis=1)[None, :, None]/4
        np.testing.assert_allclose(gates['active'], independent_active, atol=1e-12, rtol=0)
        np.testing.assert_allclose(gates['active']+gates['quiet'], independent_content, atol=1e-12, rtol=0)
        zero = gate_projected_tiles(appearance, np.zeros_like(activity), g)
        unit = gate_projected_tiles(appearance, np.ones_like(activity), g)
        np.testing.assert_array_equal(zero['active'], np.zeros_like(appearance))
        np.testing.assert_allclose(unit['quiet'], 0, atol=1e-12, rtol=0)
        rows.append(dict(video_id=vid, geometry=g, maximum_overlap_error=float(np.max(abs(actual-expected))),
                         maximum_gate_error=float(np.max(abs(gates['active']-independent_active))),
                         content_fraction=actual.sum(axis=1).tolist()))
    square = dict(side=224, left=0, top=0, resized_width=224, resized_height=224)
    np.testing.assert_array_equal(overlap_matrix(square), np.eye(16))
    assert sha(protocol_path) == publication['hashes']['protocol.json']
    dump(output/'geometry_checks.json', rows)
    dump(output/'receipt.json', dict(status='passed_geometry_math_only', videos=32,
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={n: sha(HERE/n) for n in ['motion_appearance_geometry.py', 'probe_motion_appearance_geometry.py', 'MOTION_APPEARANCE_GEOMETRY_PROTOCOL.md']},
         dino_publication_sha256=sha(publication_path), dino_protocol_sha256=sha(protocol_path),
         outputs={'geometry_checks.json': sha(output/'geometry_checks.json')},
         maximum_overlap_error=max(r['maximum_overlap_error'] for r in rows),
         maximum_gate_error=max(r['maximum_gate_error'] for r in rows),
         new_feature_arrays_derived=False, detector_benchmark_run=False, label_inputs=0,
         new_encoder_forwards=0, new_trainable_heads=0, paid_calls=0,
         scope='Exact rectangular area versus independent dense subpixel raster for published geometry metadata only;not physical motion alignment,feature preparation or detector accuracy.'))
    print(json.dumps(dict(status='passed_geometry_math_only', videos=32)), flush=True)


if __name__ == '__main__':main()
