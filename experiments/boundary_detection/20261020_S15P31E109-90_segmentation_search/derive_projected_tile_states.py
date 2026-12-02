"""Label-free frozen-cache derivation;no decoding or encoder inference."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from projected_tile_states import summarize

NAME='20261020_dino_projected_set_states_v1'


def main():
    out=HERE/'feature_sets'/NAME;out.mkdir(exist_ok=False);(out/'features').mkdir()
    source=HERE/'feature_sets/20261020_dino_letterbox_2fps_attempt2';guard=json.loads((source/'publication_validation.json').read_text());assert guard['status']=='passed'
    assert all(sha(source/n)==h for n,h in guard['hashes'].items())
    parent=json.loads((source/'protocol.json').read_text());records=json.loads((source/'receipts.json').read_text());assert len(records)==32 and set(records)=={r['id'] for r in parent['inputs']}
    projection=np.random.default_rng(90).standard_normal((768,32))/np.sqrt(32);matrix=out/'projection_matrix.csv';np.savetxt(matrix,projection,delimiter=',',fmt='%.17g');np.testing.assert_array_equal(np.loadtxt(matrix,delimiter=','),projection)
    names=['derive_projected_tile_states.py','projected_tile_states.py','PROJECTED_TILE_STATE_PROTOCOL.md']
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in names},source_feature_set=source.name,source_publication_sha256=sha(source/'publication_validation.json'),source_metadata_hashes=guard['hashes'],source_records=records,inputs=parent['inputs'],numpy=np.__version__,seed=90,projection_shape=[768,32],projection_csv_sha256=sha(matrix),projection_array_sha256=hashlib.sha256(projection.astype('<f8').tobytes()).hexdigest(),views={'positioned':512,'sorted':512,'global_projected':32},sample_fps=2,serialization='float32 features;float64 times;source vectors renormalized float64',numerical_threads=1,concurrent_run='W55 producer live during preparation;not isolated latency',source_encoder_usage=guard['encoder_usage'],label_inputs=0,new_decoded_frames=0,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0)
    dump(out/'protocol.json',protocol);result={}
    with threadpool_limits(limits=1):
        for vid,record in sorted(records.items()):
            path=ROOT/record['source'];assert sha(path)==record['sha256']
            with np.load(path) as data:times=data['times'].copy();views=summarize(data['dino_tiles'],data['dino_mean'],projection)
            np.testing.assert_array_equal(times,np.arange(len(times))/2)
            target=out/'features'/(vid+'.npz');np.savez_compressed(target,times=times,**{n:x.astype(np.float32) for n,x in views.items()})
            result[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(times),views={n:list(x.shape) for n,x in views.items()},parent_cache_sha256=record['sha256']);dump(out/'receipts.json',result)
            print(json.dumps(dict(event='projected_tile_video',video_id=vid,completed=len(result))),flush=True)
    assert all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    dump(out/'validation.json',dict(status='passed',videos=32,frames=sum(r['samples'] for r in result.values()),views=protocol['views'],protocol_sha256=sha(out/'protocol.json'),receipts_sha256=sha(out/'receipts.json'),label_inputs=0,new_decoded_frames=0,new_encoder_forwards=0,paid_calls=0,detector_benchmark_run=False))


if __name__=='__main__':main()
