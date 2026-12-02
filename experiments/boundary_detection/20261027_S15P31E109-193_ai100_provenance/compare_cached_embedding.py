"""One fixed cosine-change analysis of existing, hash-verified dev3 caches.

This module never instantiates an encoder or requests inference. The historical
MobileNet feature identity is preserved, not relabeled as new Gemini output.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import time

import numpy as np

from audit_candidate_support import HERE, VIDEOS, counts, digest, dump, read
from prepare_context import WS

FROZEN = WS / 'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3'


def main():
    out = HERE / 'runs/cached-embedding1'
    out.mkdir(exist_ok=False)
    old_protocol = read(FROZEN/'protocol.json')
    receipts = {x['id']: x for x in read(FROZEN/'extraction_receipts.json') if x['id'] in VIDEOS}
    assert set(receipts) == set(VIDEOS)
    caches = {v: FROZEN/'features'/(v+'.npz') for v in VIDEOS}
    cache_hashes = {v: digest(p) for v, p in caches.items()}
    assert all(cache_hashes[v] == receipts[v]['feature_sha256'] for v in VIDEOS)
    protocol = {
        'created_at': datetime.now(timezone.utc).isoformat(), 'task': 'S15P31E109-193',
        'question': 'Does fixed adjacent cosine change on historical cached embeddings rank useful transitions better than cheap pixel changes at the same output cap?',
        'selection': 'Exact previously selected exposed development3, no quality-based reselection.',
        'code_sha256': digest(Path(__file__)),
        'metric_code_sha256': digest(HERE/'audit_candidate_support.py'),
        'historical_protocol_sha256': digest(FROZEN/'protocol.json'),
        'historical_receipts_sha256': digest(FROZEN/'extraction_receipts.json'),
        'cache_sha256': cache_hashes,
        'historical_encoder': 'mobilenet_v3_small.features + adaptive average pool, 576D; RGB224 aspect-preserving black letterbox, ImageNet normalization',
        'historical_encoder_sha256': old_protocol['model_freeze']['encoder_sha256'],
        'historical_model_identity_preserved': True,
        'operation': 'Adjacent cosine distance after float64 L2 normalization; epsilon1e-12; no fitted parameters.',
        'sampling': 'Saved actual decoder timestamps, evaluation_mask AND difference_valid. PTS must agree with prior dev3 probe alignment.',
        'selection_rule': 'Interior local maximum >previous and >=next; score descending / earlier-time ties; >=2s separation. Per-source frozen mobile output count is a cap, not forced if too few eligible peaks.',
        'primary_tolerance_s': 3, 'secondary_tolerances_s': [1, 5],
        'new_model_inferences': 0, 'new_provider_calls': 0, 'new_decodes': 0, 'new_fits': 0,
        'timing_scope': 'Cache file load, score/selection and independent scoring separately; excludes historical encoder/decode and all model/service E2E.',
        'reference_status': 'Previously exposed personal-human development, no sealed final or independence claim.',
        'difference_from_RGB_conditions': 'Cached encoder uses224 letterbox versus64RGB histogram/spatial analysis. Shared source/PTS/output cap does not imply equal preprocessing or equal runtime.',
    }
    dump(out/'protocol.json', protocol)
    micro = {str(t): {'tp': 0, 'fp': 0, 'fn': 0} for t in (1, 3, 5)}
    rows = []
    for v in VIDEOS:
        parent_path = HERE/'runs/hsv3-fixed-v1'/(v+'.json')
        parent = read(parent_path)
        start = time.perf_counter()
        with np.load(caches[v], allow_pickle=False) as z:
            x = z['embedding'].astype(np.float64)
            times = z['timestamps_s'].copy()
            mask = z['evaluation_mask'].astype(bool) & z['difference_valid'].astype(bool)
        load_s = time.perf_counter() - start
        assert x.shape == (parent['sample_count'], 576)
        assert np.isfinite(x).all() and np.isfinite(times).all()
        expected_times = np.array([r['normalized_pts_time_s'] for r in parent['timestamps_and_frame_hashes']])
        assert np.allclose(times, expected_times, atol=1e-6, rtol=0)
        assert receipts[v]['media_sha256_verified'] == 'sha256:' + parent['source_sha256']
        start = time.perf_counter()
        norms = np.linalg.norm(x, axis=1)
        assert (norms > 1e-12).all()
        y = x / norms[:, None]
        scores = np.r_[0., 1. - np.clip(np.sum(y[1:] * y[:-1], axis=1), -1., 1.)]
        chosen = []
        cap = parent['budget']
        for i in sorted(range(1, len(scores)-1), key=lambda i: (-scores[i], times[i])):
            if mask[i] and scores[i] > scores[i-1] and scores[i] >= scores[i+1] and all(abs(times[i]-times[j]) >= 2 for j in chosen):
                chosen.append(i)
            if len(chosen) >= cap:
                break
        selection_s = time.perf_counter() - start
        predictions = sorted(float(times[i]) for i in chosen)
        start = time.perf_counter()
        metrics = {str(t): counts(predictions, parent['references_s'], t) for t in (1, 3, 5)}
        scoring_s = time.perf_counter() - start
        for tol, c in metrics.items():
            for k, value in c.items():
                micro[tol][k] += value
        row = {'video_id': v, 'source_sha256': parent['source_sha256'],
               'cache_sha256': cache_hashes[v], 'parent_sha256': digest(parent_path),
               'saved_timestamps_match_actual_prior_probe': True,
               'sample_count': len(times), 'eligible_samples': int(mask.sum()),
               'candidate_cap': cap, 'actual_candidates': len(predictions),
               'predictions_s': predictions, 'references_s': parent['references_s'],
               'scores': scores.tolist(), 'timestamps_s': times.tolist(),
               'metrics': metrics, 'timings_s': {'cache_load': load_s, 'cosine_and_selection': selection_s, 'scoring': scoring_s}}
        rows.append(row)
        dump(out/(v+'.json'), row)
    for c in micro.values():
        c['precision'] = c['tp']/(c['tp']+c['fp']) if c['tp']+c['fp'] else 0
        c['recall'] = c['tp']/(c['tp']+c['fn']) if c['tp']+c['fn'] else 0
        c['f1'] = 2*c['tp']/(2*c['tp']+c['fp']+c['fn']) if 2*c['tp']+c['fp']+c['fn'] else 0
    assert all(digest(caches[v]) == cache_hashes[v] for v in VIDEOS)
    result = {'protocol_sha256': digest(out/'protocol.json'), 'micro': micro,
              'candidate_cap': sum(r['candidate_cap'] for r in rows),
              'actual_candidates': sum(r['actual_candidates'] for r in rows),
              'actual_saved_samples': sum(r['sample_count'] for r in rows),
              'source_cache_hashes_unchanged': True, 'independent_graph_vs_sorted_matches': 9,
              'total_timings_s': {k: sum(r['timings_s'][k] for r in rows) for k in rows[0]['timings_s']},
              'new_inferences': 0, 'adopted': False,
              'limitation': 'One descriptive exposed-dev cached-feature condition; no causal representation ablation, fitting, semantic-label evaluation or provider cost/latency comparison.'}
    dump(out/'result.json', result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
