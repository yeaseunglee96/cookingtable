"""Independently reconstruct fixed tile pooling from original caches, no models."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from search import HERE, ROOT, sha, dump


def verify(cache_id):
    out=HERE/'feature_sets'/cache_id
    target=out/'independent_cache_validation.json';assert not target.exists()
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    source=HERE/'feature_sets'/protocol['source_feature_set']
    assert sha(source/'protocol.json')==protocol['source_protocol_sha256']
    assert sha(source/'receipts.json')==protocol['source_receipts_sha256']
    assert sha(source/'independent_cache_validation.json')==protocol['source_independent_validation_sha256']
    originals=json.loads((source/'receipts.json').read_text(encoding='utf-8'))
    records=json.loads((out/'receipts.json').read_text(encoding='utf-8'))
    assert set(records)==set(originals)=={i['id'] for i in protocol['inputs']} and len(records)==32
    checked=[]
    for vid,record in records.items():
        assert sha(ROOT/record['source'])==record['sha256']
        assert sha(ROOT/originals[vid]['source'])==record['source_tile_sha256']==originals[vid]['sha256']
        with np.load(ROOT/originals[vid]['source']) as cache:
            original_times=cache['times'].copy();tiles=cache['dino_tiles'].astype(np.float64)
        with np.load(ROOT/record['source']) as cache:arrays={key:cache[key].copy() for key in cache.files}
        n=len(original_times);assert tiles.shape==(n,16,768) and n==record['samples']
        assert np.array_equal(arrays.pop('times'),original_times)
        assert set(arrays)=={'tile_uniform','tile_variance','tile_motion','video_weights','motion_weights'}
        for key,value in arrays.items():
            assert np.isfinite(value).all() and value.dtype==np.float32
            assert hashlib.sha256(value.tobytes()).hexdigest()==record['output_array_sha256'][key]
        lengths=np.sqrt(np.sum(tiles*tiles,axis=2))
        tiles=tiles/np.maximum(lengths[:,:,None],1e-12)
        tile_means=np.array([tiles[:,j,:].mean(axis=0) for j in range(16)])
        variances=np.array([np.mean(np.sum((tiles[:,j,:]-tile_means[j])**2,axis=1)) for j in range(16)])
        var_fallback=variances.sum()<=1e-10
        weights=np.full(16,1/16) if var_fallback else variances/variances.sum()
        assert var_fallback==record['video_uniform_fallback']
        np.testing.assert_allclose(arrays['video_weights'],weights,atol=1e-7,rtol=1e-6)
        maximum_error=0.;motion_fallback=0
        for t in range(n):
            delta=tiles[min(n-1,t+2)]-tiles[max(0,t-2)]
            motion=np.array([np.dot(row,row) for row in delta]);fallback=motion.sum()<=1e-10
            motion_fallback+=int(fallback)
            w=np.full(16,1/16) if fallback else motion/motion.sum()
            np.testing.assert_allclose(arrays['motion_weights'][t],w,atol=1e-7,rtol=1e-6)
            expected={'tile_uniform':sum(tiles[t])/16,
                'tile_variance':sum(tiles[t,j]*weights[j] for j in range(16)),
                'tile_motion':sum(tiles[t,j]*w[j] for j in range(16))}
            for key,value in expected.items():
                value=value/max(np.sqrt(np.dot(value,value)),1e-12)
                error=float(np.max(abs(value-arrays[key][t])));maximum_error=max(maximum_error,error)
                assert error<2e-6,(vid,t,key,error)
        assert motion_fallback==record['motion_uniform_fallback_frames']
        for key in ['tile_uniform','tile_variance','tile_motion']:
            assert arrays[key].shape==(n,768)
            norms=np.linalg.norm(arrays[key],axis=1)
            assert np.all((abs(norms-1)<2e-6)|(norms<1e-10))
        checked.append(dict(video_id=vid,frames=n,max_vector_abs_error=maximum_error,
            video_uniform_fallback=bool(var_fallback),motion_uniform_fallback_frames=motion_fallback))
        print(json.dumps(dict(event='motion_tile_independently_checked',video=vid,completed=len(checked),max_error=maximum_error)),flush=True)
    result=dict(status='passed',videos_checked=32,derived_frames=sum(r['frames'] for r in checked),
        scope='Independent per-tile temporal variance and per-frame scalar weighted pooling reconstruction from original serialized tiles;all outputs,timestamps,weights,norms and hashes checked. No segmentation score or semantic-validity claim.',
        verifier_sha256=sha(Path(__file__)),protocol_sha256=sha(out/'protocol.json'),receipts_sha256=sha(out/'receipts.json'),checks=checked,
        new_encoder_forwards=0,paid_calls=0)
    dump(target,result)
    print(json.dumps({key:value for key,value in result.items() if key!='checks'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('cache_id');verify(parser.parse_args().cache_id)
