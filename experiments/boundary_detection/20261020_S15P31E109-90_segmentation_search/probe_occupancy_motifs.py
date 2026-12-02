"""Independent direct-bin replay of all audited occupancy motifs; not a detector."""
import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump
from occupancy_motifs import temporal_motifs, exemplar_indices, reference_videos, VIEWS


def direct_bins(values, h):
    """Independent direct slice means, deliberately no cumulative/prefix sums."""
    result = np.zeros((len(values), 4, 12))
    for i in range(2*h, len(values)-2*h+1):
        for j in range(4):
            result[i, j] = values[i+(j-2)*h:i+(j-1)*h].mean(axis=0)
    return result


def main(name):
    assert Path(name).name == name and name not in ['.', '..']
    out = HERE/'diagnostics'/name;out.mkdir(exist_ok=False)
    start = time.perf_counter()
    source = HERE/'runs/20261020_wave51_border_changes32'
    protocol = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    assert json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    folder = HERE/'feature_sets/20261020_border_occupancy_4fps_v1'
    validation = json.loads((folder/'validation.json').read_text(encoding='utf-8'))
    audit = json.loads((folder/'independent_validation.json').read_text(encoding='utf-8'))
    assert validation['status'] == audit['status'] == 'passed'
    assert audit['input_hashes']['validation.json'] == sha(folder/'validation.json')
    assert audit['input_hashes']['receipts.json'] == sha(folder/'receipts.json')
    records = json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
    inputs = protocol['inputs'];folds = protocol['fold_by_video']
    assert len(inputs) == 32 and len({r['source_group'] for r in inputs}) == 22
    assert sum(len(r['boundaries']) for r in inputs) == 419
    pools = [];banks = [];checks = [];samples = 0;maximum_error = 0.
    by_id = {r['id']: r for r in inputs}
    # Only metadata (id/group/fold), no query GT argument, enters pool generation.
    identity = [{k: r[k] for k in ['id', 'source_group']} for r in inputs]
    for fold, query in itertools.product(range(4), sorted(by_id)):
        refs = reference_videos(identity, folds, fold, query)
        assert all(folds[r] != fold and by_id[r]['source_group'] != by_id[query]['source_group'] for r in refs)
        pools.append(dict(outer_fold=fold, query_video=query, reference_videos=refs))
    old = json.loads((HERE/'runs/20261020_wave42_joint_profiles32/reference_pools.json').read_text(encoding='utf-8'))
    old_projected = [{k: r[k] for k in ['outer_fold', 'query_video', 'reference_videos']} for r in old]
    assert pools == old_projected, 'Reference exclusion differs from original fixed cohort'
    for item in inputs:
        vid = item['id'];record = records[vid];cache = ROOT/record['source']
        boundary_times = [r['time_s'] for r in item['boundaries']]
        assert sha(cache) == record['sha256'] and sha(ROOT/item['label']) == item['label_sha256']
        with np.load(cache) as arrays:
            x = arrays['occupancy'].astype(np.float64)
            for key, expected in record['arrays_sha256'].items():
                assert hashlib.sha256(arrays[key].tobytes()).hexdigest() == expected
            np.testing.assert_array_equal(arrays['times'], np.arange(len(x))/4)
        samples += len(x)
        for window in [2, 4]:
            h = 2*window;bins = direct_bins(x, h)
            positive = negative = None
            for view, order in itertools.product(VIEWS, ['signed', 'unordered']):
                actual = temporal_motifs(x, 4, window, view, order)
                # Reference centering, sorting and normalization use direct bin values.
                columns = VIEWS[view];expected = bins[:, :, columns].copy()
                expected -= expected.mean(axis=1, keepdims=True)
                if order == 'unordered':expected.sort(axis=1)
                expected = expected.reshape(len(x), -1)
                denom = np.sqrt(np.sum(expected*expected, axis=1))
                expected /= np.maximum(denom, .005*np.sqrt(expected.shape[1]))[:, None]
                error = float(np.max(abs(actual['descriptors']-expected)))
                maximum_error = max(maximum_error, error)
                assert error <= 2e-9, (vid, window, view, order, error)
                assert not actual['descriptors'][~actual['valid']].any()
                valid_indices = list(range(2*h, len(x)-2*h+1))
                assert np.flatnonzero(actual['valid']).tolist() == valid_indices
                np.testing.assert_array_equal(actual['times'], (np.arange(len(x))-.5)/4)
                if positive is None:
                    positive, negative = exemplar_indices(actual['times'], actual['valid'], boundary_times)
                    # Independent brute-force nearest and complete-context/strict-distance filter.
                    nearest = sorted(set(min(range(len(x)), key=lambda i: abs((i-.5)/4-t)) for t in boundary_times))
                    p = [i for i in nearest if 2*h <= i <= len(x)-2*h]
                    n = [i for i in range(0, len(x), 4) if 2*h <= i <= len(x)-2*h
                         and min(abs((i-.5)/4-t) for t in boundary_times) > 2]
                    assert positive.tolist() == p and negative.tolist() == n
                    banks.append(dict(video_id=vid, half_window_s=window, positive_indices=p, background_indices=n))
                checks.append(dict(video_id=vid, half_window_s=window, view=view, order=order,
                    rows=len(x), complete_contexts=int(actual['valid'].sum()), dimensions=expected.shape[1],
                    maximum_error=error, descriptor_sha256=hashlib.sha256(actual['descriptors'].tobytes()).hexdigest()))
        print(json.dumps(dict(event='motif_cache_checked', video_id=vid, samples=len(x))), flush=True)
    assert len(checks) == 384 and len(banks) == 64 and len(pools) == 128 and samples == 35524
    dump(out/'reference_pools.json', pools);dump(out/'reference_banks.json', banks);dump(out/'descriptor_checks.json', checks)
    sources = ['occupancy_motifs.py', 'test_occupancy_motifs.py', 'probe_occupancy_motifs.py', 'OCCUPANCY_MOTIF_PROTOCOL.md']
    receipt = dict(status='passed', created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in sources},
        input_hashes={n: sha(folder/n) for n in ['protocol.json', 'receipts.json', 'validation.json', 'independent_validation.json']},
        cohort_protocol_sha256=sha(source/'protocol.json'), input_cache_hashes={k:r['sha256'] for k,r in records.items()},
        checked_videos=32, checked_source_frames=samples, checked_descriptor_tables=len(checks),
        checked_complete_context_vectors=sum(r['complete_contexts'] for r in checks),
        reference_pools_checked=128, reference_bank_pairs_checked=64, maximum_descriptor_error=maximum_error,
        outputs={n: sha(out/n) for n in ['reference_pools.json', 'reference_banks.json', 'descriptor_checks.json']},
        new_decoded_frames=0, new_model_forwards=0, paid_calls=0, completed_detector_benchmark=False,
        seconds=time.perf_counter()-start,
        scope='All real-cache descriptor vectors replayed using independent direct slice means. Fixed reference pools and bank indices checked. Not performance evaluation, semantic validation or human review.')
    dump(out/'receipt.json', receipt);print(json.dumps(receipt), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--name', required=True)
    main(parser.parse_args().name)
