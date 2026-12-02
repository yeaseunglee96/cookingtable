"""Independent einsum/rank-selection and scalar dot products on every cache."""
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from derive_projected_tile_states import NAME


def main():
    folder=HERE/'feature_sets'/NAME;target=folder/'independent_validation.json';assert not target.exists()
    p=json.loads((folder/'protocol.json').read_text());v=json.loads((folder/'validation.json').read_text());records=json.loads((folder/'receipts.json').read_text());assert v['status']=='passed' and len(records)==32
    assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items())
    source=HERE/'feature_sets'/p['source_feature_set'];assert sha(source/'publication_validation.json')==p['source_publication_sha256']
    matrix=np.loadtxt(folder/'projection_matrix.csv',delimiter=',');assert sha(folder/'projection_matrix.csv')==p['projection_csv_sha256'] and hashlib.sha256(matrix.astype('<f8').tobytes()).hexdigest()==p['projection_array_sha256']
    maximum=0.;scalars=frames=values=0;rows=[]
    with threadpool_limits(limits=1):
        for vid,record in sorted(records.items()):
            origin=ROOT/p['source_records'][vid]['source'];assert sha(origin)==p['source_records'][vid]['sha256'];path=ROOT/record['source'];assert sha(path)==record['sha256']
            with np.load(origin) as data:t=data['dino_tiles'].astype(float);g=data['dino_mean'].astype(float);times=data['times'].copy()
            t=t/np.sqrt(np.einsum('ntd,ntd->nt',t,t))[:,:,None];g=g/np.sqrt(np.einsum('nd,nd->n',g,g))[:,None]
            projected=np.einsum('ntd,dk->ntk',t,matrix,optimize=False)
            expected=dict(positioned=projected.reshape(len(t),-1)/4,sorted=np.partition(projected,np.arange(16),axis=1).reshape(len(t),-1)/4,global_projected=np.einsum('nd,dk->nk',g,matrix,optimize=False))
            with np.load(path) as data:
                np.testing.assert_array_equal(data['times'],times)
                for name,x in expected.items():
                    assert data[name].dtype==np.float32 and data[name].shape==x.shape
                    error=float(np.max(abs(data[name].astype(float)-x)));maximum=max(maximum,error);assert error<=3e-7
                    values+=x.size
            for n in sorted(set([0,len(t)//2,len(t)-1])):
                for tile in [0,5,10,15]:
                    for k in [0,31]:
                        direct=math.fsum(float(x*y) for x,y in zip(t[n,tile],matrix[:,k]));assert abs(direct-projected[n,tile,k])<=1e-12;scalars+=1
            rows.append(dict(video_id=vid,samples=len(t),maximum_serialization_error=maximum));frames+=len(t)
            print(json.dumps(dict(event='projected_tile_independent_video',video_id=vid,completed=len(rows))),flush=True)
    assert frames==17762 and scalars==768
    proof=dict(status='passed',videos=32,frames=frames,feature_values_independently_recomputed=values,scalar_dot_samples=scalars,maximum_serialization_error=maximum,source_hashes={n:sha(HERE/n) for n in ['verify_projected_tile_states.py','derive_projected_tile_states.py','projected_tile_states.py','test_projected_tile_states.py','PROJECTED_TILE_STATE_PROTOCOL.md']},input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','receipts.json','projection_matrix.csv']},cache_sha256={vid:r['sha256'] for vid,r in records.items()},rows=rows,detector_benchmark_run=False,new_encoder_forwards=0,paid_calls=0,scope='Every projected coordinate independently recomputed by explicit einsum and rank partition;float32 error checked. Scalar fsum samples. Tile-list permutation is a mathematical property,not real-image invariance or verified semantics. No GT or detector metrics.')
    dump(target,proof)
    (folder/'README.md').write_text('# Fixed projected DINO tile-state preparation\n\n32videos/17762cached2fps frames. Position-specific and tile-order-invariant512coordinate views plus32coordinate projected global control. All coordinates independently recomputed;768scalar dot samples. No labels,new image/encoder work,learned head or paid call. This is feature preparation,not a detector result. Source extraction usage is retained in protocol.json.\n',encoding='utf-8')
    print(json.dumps({k:proof[k] for k in ['status','frames','feature_values_independently_recomputed','scalar_dot_samples','maximum_serialization_error','detector_benchmark_run']}),flush=True)


if __name__=='__main__':main()
