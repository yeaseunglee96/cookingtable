"""Attach only verified unlabeled cached pools; no models,labels or fitted weights."""
import hashlib
import json
import numpy as np
from search import HERE, ROOT, sha


FEATURES={'dino_tile_uniform':'tile_uniform','dino_tile_variance':'tile_variance','dino_tile_motion':'tile_motion'}


def attach_motion_tiles(data,items,cfg):
    assert cfg['motion_tile_feature_set']=='20261020_motion_tile_pool_v1'
    folder=HERE/'feature_sets'/cfg['motion_tile_feature_set']
    validation=json.loads((folder/'independent_cache_validation.json').read_text(encoding='utf-8'))
    assert validation['status']=='passed' and validation['videos_checked']==32
    receipts=json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
    assert {i['id'] for i in items}==set(receipts) and len(items)==32
    records={}
    for item in items:
        vid=item['id'];record=receipts[vid];path=ROOT/record['source']
        assert sha(path)==record['sha256']
        with np.load(path) as cache:
            assert np.array_equal(cache['times'],data[vid]['times'])
            for feature,key in FEATURES.items():
                z=cache[key].copy();assert z.shape==(len(data[vid]['times']),768) and np.isfinite(z).all()
                assert hashlib.sha256(z.tobytes()).hexdigest()==record['output_array_sha256'][key]
                assert feature not in data[vid];data[vid][feature]=z
        records[vid]=dict(cache_sha256=record['sha256'],source_tile_sha256=record['source_tile_sha256'],
            output_array_sha256={feature:record['output_array_sha256'][key] for feature,key in FEATURES.items()})
    return dict(feature_set=folder.name,protocol_sha256=sha(folder/'protocol.json'),receipts_sha256=sha(folder/'receipts.json'),
        independent_cache_validation_sha256=sha(folder/'independent_cache_validation.json'),source_sha256=sha(__file__),
        records=records,feature_keys=list(FEATURES),new_encoder_forwards=0,paid_calls=0,
        scope='Load previously verified per-video activity-weighted pools. No query/reference labels enter feature construction.')
