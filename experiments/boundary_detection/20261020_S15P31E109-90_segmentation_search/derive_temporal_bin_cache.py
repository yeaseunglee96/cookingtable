"""Label-free frozen-cache derivation of signed temporal-bin contrasts."""
from datetime import datetime,timezone
import json
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from segment_template_energy import FeatureMoments
from temporal_bin_features import temporal_bins

NAME='20261021_projected_temporal_bins_v1'
VIEWS=['positioned','sorted','global_projected']
WINDOWS=[1,2,4]


def main():
    out=HERE/'feature_sets'/NAME;out.mkdir(exist_ok=False);(out/'features').mkdir()
    source=HERE/'feature_sets/20261020_dino_projected_set_states_v1'
    guard=json.loads((source/'publication_validation.json').read_text());assert guard['status']=='passed'
    assert all(sha(source/n)==h for n,h in guard['hashes'].items())
    parent=json.loads((source/'protocol.json').read_text());records=json.loads((source/'receipts.json').read_text())
    items={r['id']:r for r in parent['inputs']};assert len(items)==32 and set(items)==set(records)
    names=['derive_temporal_bin_cache.py','temporal_bin_features.py','segment_template_energy.py','TEMPORAL_BIN_PROTOCOL.md']
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},source_feature_set=source.name,
        source_publication_sha256=sha(source/'publication_validation.json'),source_metadata_hashes=guard['hashes'],
        source_records=records,source_encoder_usage=guard['source_encoder_usage'],inputs=parent['inputs'],
        views=parent['views'],half_widths_s=WINDOWS,bins=3,
        dimensions_by_key={v+'_w'+str(w):3*parent['views'][v] for v in VIEWS for w in WINDOWS},
        numpy=np.__version__,numerical_threads=1,sample_fps=2,
        serialization='float32 descriptors,float64 timestamps;unlabeled whole-video time-weighted RMS;local signed bin contrasts',
        edge_rule='Constant first/last normalized feature extension;three full equal-width bins;no timestamp movement',
        detector_benchmark_run=False,label_inputs=0,new_decoded_frames=0,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0)
    dump(out/'protocol.json',protocol);result={};normalizers={};values=frames=0
    with threadpool_limits(limits=1):
        for vid,record in sorted(records.items()):
            path=ROOT/record['source'];assert sha(path)==record['sha256'];arrays={};normalizers[vid]={};edge_counts={}
            with np.load(path) as data:
                times=data['times'].astype(float);np.testing.assert_array_equal(times,np.arange(len(times))/2)
                for view in VIEWS:
                    x=data[view].astype(float);assert x.shape==(len(times),parent['views'][view])
                    m=FeatureMoments(times,x,items[vid]['duration_s'])
                    normalizers[vid][view]=dict(center=m.center.tolist(),variance=m.variance,scale=m.scale)
                    for w in WINDOWS:
                        name=view+'_w'+str(w);arrays[name]=temporal_bins(m,times,w).astype(np.float32)
                        edge_counts[name]=int(np.sum((times-w<0)|(times+w>m.duration)))
                        values+=arrays[name].size
            target=out/'features'/(vid+'.npz');np.savez_compressed(target,times=times,**arrays)
            result[vid]=dict(source=target.relative_to(ROOT).as_posix(),sha256=sha(target),samples=len(times),
                parent_cache_sha256=record['sha256'],shapes={n:list(a.shape) for n,a in arrays.items()},edge_extended_centers=edge_counts)
            frames+=len(times);dump(out/'receipts.json',result)
            print(json.dumps(dict(event='temporal_bin_video',video_id=vid,completed=len(result))),flush=True)
    assert frames==17762 and len(normalizers)==32
    dump(out/'normalizers.json',normalizers)
    assert all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    dump(out/'validation.json',dict(status='passed_preparation_only',videos=32,frames=frames,feature_values=values,
        protocol_sha256=sha(out/'protocol.json'),receipts_sha256=sha(out/'receipts.json'),normalizers_sha256=sha(out/'normalizers.json'),
        label_inputs=0,detector_benchmark_run=False,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0))


if __name__=='__main__':main()
