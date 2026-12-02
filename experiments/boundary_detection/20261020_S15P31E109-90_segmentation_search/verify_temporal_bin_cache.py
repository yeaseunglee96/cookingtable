"""Independent sparse-overlap and scalar-fsum audit of every temporal-bin value."""
from datetime import datetime,timezone
import json
import math
import numpy as np
from scipy.sparse import csr_matrix
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump


def overlap_weights(edges,centers,half_width):
    rr=[];cc=[];vv=[];n=len(edges)-1;duration=edges[-1]
    for i,t in enumerate(centers):
        for k in range(3):
            a=t-half_width+2*half_width*k/3;b=t-half_width+2*half_width*(k+1)/3
            start=max(0,int(np.searchsorted(edges,a,side='right'))-1)
            stop=min(n,int(np.searchsorted(edges,b,side='left')))
            for j in range(start,stop):
                mass=max(0.,min(b,edges[j+1])-max(a,edges[j]))/(b-a)
                if mass:rr.append(3*i+k);cc.append(j);vv.append(mass)
            for j,mass in [(0,max(0.,min(b,0)-a)/(b-a)),(n-1,max(0.,b-max(a,duration))/(b-a))]:
                if mass:rr.append(3*i+k);cc.append(j);vv.append(mass)
    result=csr_matrix((vv,(rr,cc)),shape=(3*len(centers),n))
    np.testing.assert_allclose(np.asarray(result.sum(axis=1)).ravel(),1,atol=2e-12,rtol=0)
    return result


def main():
    out=HERE/'feature_sets/20261021_projected_temporal_bins_v1';target=out/'independent_validation.json';assert not target.exists()
    p=json.loads((out/'protocol.json').read_text());v=json.loads((out/'validation.json').read_text());assert v['status']=='passed_preparation_only'
    assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items())
    assert sha(out/'protocol.json')==v['protocol_sha256'] and sha(out/'receipts.json')==v['receipts_sha256'] and sha(out/'normalizers.json')==v['normalizers_sha256']
    parent=HERE/'feature_sets'/p['source_feature_set'];assert sha(parent/'publication_validation.json')==p['source_publication_sha256']
    records=json.loads((out/'receipts.json').read_text());normalizers=json.loads((out/'normalizers.json').read_text());items={r['id']:r for r in p['inputs']}
    assert len(records)==32 and set(records)==set(items)==set(normalizers)
    worst=0.;frames=values=0;samples=[];weight_rows=0;normalizer_count=0
    with threadpool_limits(limits=1):
        for vid,record in sorted(records.items()):
            original=ROOT/p['source_records'][vid]['source'];cached=ROOT/record['source']
            assert sha(original)==p['source_records'][vid]['sha256']==record['parent_cache_sha256'] and sha(cached)==record['sha256']
            with np.load(original) as raw,np.load(cached) as data:
                times=raw['times'].astype(float);np.testing.assert_array_equal(data['times'],times);np.testing.assert_array_equal(times,np.arange(len(times))/2)
                edges=np.r_[times,items[vid]['duration_s']];weights=np.diff(edges);frames+=len(times)
                operators={w:overlap_weights(edges,times,w) for w in p['half_widths_s']};weight_rows+=sum(m.shape[0] for m in operators.values())
                assert set(data.files)=={'times',*p['dimensions_by_key']}
                for view,d in p['views'].items():
                    x=raw[view].astype(float);mu=np.average(x,axis=0,weights=weights)
                    variance=float(np.average(np.einsum('ij,ij->i',x-mu,x-mu),weights=weights));scale=np.sqrt(variance) if variance>1e-12 else 1.
                    actual=normalizers[vid][view];np.testing.assert_allclose(actual['center'],mu,atol=1e-12,rtol=0)
                    np.testing.assert_allclose([actual['variance'],actual['scale']],[variance,scale],atol=1e-12,rtol=0);normalizer_count+=1
                    x=(x-mu)/scale
                    for w,operator in operators.items():
                        name=view+'_w'+str(w);means=(operator@x).reshape(len(times),3,d)
                        expected=((means-means.mean(axis=1,keepdims=True))/math.sqrt(3)).reshape(len(times),3*d)
                        actual=data[name].astype(float);assert list(actual.shape)==record['shapes'][name]==[len(times),3*d]
                        error=float(np.max(np.abs(actual-expected)));np.testing.assert_allclose(actual,expected,atol=1e-7,rtol=0)
                        worst=max(worst,error);values+=actual.size
                        assert record['edge_extended_centers'][name]==int(np.sum((times-w<0)|(times+w>edges[-1])))
                        for ti in [0,len(times)//2,len(times)-1]:
                            for block in range(3):
                                col=(7*block+ti)%d;bins=[]
                                for k in range(3):
                                    a=times[ti]-w+2*w*k/3;b=times[ti]-w+2*w*(k+1)/3
                                    terms=[max(0,min(b,r)-max(a,l))*z for l,r,z in zip(edges[:-1],edges[1:],x[:,col])]
                                    terms += [max(0,min(b,0)-a)*x[0,col],max(0,b-max(a,edges[-1]))*x[-1,col]]
                                    bins.append(math.fsum(terms)/(b-a))
                                scalar=(bins[block]-math.fsum(bins)/3)/math.sqrt(3)
                                assert abs(scalar-actual[ti,block*d+col])<=1e-7
                                samples.append(dict(video_id=vid,key=name,time_index=ti,block=block,coordinate=col,scalar=scalar,cached=float(actual[ti,block*d+col])))
            print(json.dumps(dict(event='independent_temporal_bin_video',video_id=vid,completed=frames,maximum_error=worst)),flush=True)
    assert frames==17762 and values==v['feature_values'] and normalizer_count==96 and len(samples)==2592
    dump(out/'scalar_samples.json',samples)
    names=['verify_temporal_bin_cache.py','derive_temporal_bin_cache.py','temporal_bin_features.py','segment_template_energy.py','TEMPORAL_BIN_PROTOCOL.md','test_temporal_bins.py']
    dump(target,dict(status='passed_preparation_only',checked_utc=datetime.now(timezone.utc).isoformat(),videos=32,frames=frames,
        feature_values_independently_recomputed=values,normalizers_independently_checked=normalizer_count,sparse_overlap_rows_checked=weight_rows,
        scalar_fsum_samples=len(samples),maximum_float32_absolute_error=worst,
        source_hashes={n:sha(HERE/n) for n in names},input_hashes={n:sha(out/n) for n in ['protocol.json','validation.json','receipts.json','normalizers.json']},
        scalar_samples_sha256=sha(out/'scalar_samples.json'),cache_sha256={vid:r['sha256'] for vid,r in records.items()},
        detector_benchmark_run=False,label_inputs=0,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0,
        scope='Every native coordinate rebuilt with independent sparse cell-overlap/edge-extension weights and separate normalization;2592scalar fsum samples. Not detector metrics,reference-bank validation or arbitrary-anchor adapter validation.'))


if __name__=='__main__':main()
