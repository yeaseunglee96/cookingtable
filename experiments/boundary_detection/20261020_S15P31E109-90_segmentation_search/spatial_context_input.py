"""Unlearned spatial feature projection for the existing exemplar comparator."""
import json
from pathlib import Path
import hashlib
import numpy as np
from search import HERE,ROOT,sha


def projection_matrix(source_dim,output_dim,seed):
    matrix=np.random.default_rng(seed).standard_normal((source_dim,output_dim),dtype=np.float32)
    return matrix/np.sqrt(np.float32(output_dim))


def project_tiles(tiles,matrix):
    tiles=np.asarray(tiles,np.float32)
    assert tiles.ndim==3 and tiles.shape[1:]==(16,768)
    tiles=tiles/np.maximum(np.linalg.norm(tiles,axis=-1,keepdims=True),1e-12)
    flat=tiles.reshape(len(tiles),-1)/4
    z=flat@matrix
    return z/np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12)


def attach_spatial(data,items,cfg):
    folder=HERE/'feature_sets'/cfg['spatial_feature_set']
    validation=json.loads((folder/'validation.json').read_text(encoding='utf-8'))
    independent=json.loads((folder/'independent_cache_validation.json').read_text(encoding='utf-8'))
    assert validation['status']=='passed' and validation['videos']==32 and independent['status']=='passed' and independent['videos_checked']==32
    assert len(items)==32,'No partial-cohort spatial exemplar run'
    receipts=json.loads((folder/'receipts.json').read_text(encoding='utf-8'))
    matrix=projection_matrix(16*768,cfg['spatial_projection_dim'],cfg['spatial_projection_seed'])
    records={}
    for item in items:
        vid=item['id'];r=receipts[vid];path=ROOT/r['source'];assert sha(path)==r['sha256']
        with np.load(path) as loaded:
            assert np.array_equal(loaded['times'],data[vid]['times'])
            z=project_tiles(loaded['dino_tiles'],matrix)
        assert z.shape==(len(data[vid]['times']),cfg['spatial_projection_dim']) and np.isfinite(z).all()
        data[vid][cfg['spatial_feature_key']]=z
        records[vid]=dict(raw_cache_sha256=r['sha256'],projection_output_shape=list(z.shape),projection_output_sha256=hashlib.sha256(z.tobytes()).hexdigest())
    return dict(feature_set=folder.name,feature_protocol_sha256=sha(folder/'protocol.json'),feature_validation_sha256=sha(folder/'validation.json'),
                independent_cache_validation_sha256=sha(folder/'independent_cache_validation.json'),projection_seed=cfg['spatial_projection_seed'],
                projection_shape=list(matrix.shape),projection_sha256=hashlib.sha256(matrix.tobytes()).hexdigest(),numpy=np.__version__,
                source_sha256=sha(Path(__file__)),feature_key=cfg['spatial_feature_key'],records=records,
                notes='Each serialized tile is unit normalized; 16 tiles are concatenated and divided by 4; fixed seeded Gaussian projection then frame unit normalization. No fitted statistics, model updates or GT enter this transform.')
