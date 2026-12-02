"""All exact-time memberships/descriptors and distinct-event distance preparation."""
from datetime import datetime,timezone
import gzip
import hashlib
import json
import subprocess
import numpy as np
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from motion_boundary_inputs import MotionBoundaryInputs
from motion_temporal_features import view_spec
from temporal_boundary_banks import event_squared_distances,nearest_mean
from verify_temporal_bin_cache import overlap_weights

NAME='20261021_motion_boundary_inputs_v1'


def digest(x):return hashlib.sha256(np.asarray(x,dtype='<f8').tobytes()).hexdigest()


def independent_bank(item,anchors):
    truth=[b['time_s'] for b in item['boundaries']];duration=item['duration_s']
    aug=[(i,t+d,d) for i,t in enumerate(truth) for d in [-.5,0.,.5] if 0<=t+d<=duration]
    uniform=[];t=1.
    while t<duration:
        if min(abs(t-b) for b in truth)>2+1e-9:uniform.append(t)
        t+=2
    proposal=[float(t) for t in anchors if min(abs(t-b) for b in truth)>2+1e-9]
    fallback=not proposal
    if fallback:proposal=list(uniform)
    return dict(positive_times=truth,augmented_times=[x[1] for x in aug],augmented_event_index=[x[0] for x in aug],
        augmented_offsets=[x[2] for x in aug],dropped_augmented_centers=3*len(truth)-len(aug),
        negatives=dict(uniform=uniform,proposals=proposal),proposal_uniform_fallback=fallback)


def main():
    out=HERE/'diagnostics'/NAME;out.mkdir(exist_ok=False)
    archive=QueryScoreArchive('20261020_wave36_query_calibration32');inputs=MotionBoundaryInputs(archive)
    names=['probe_motion_boundary_inputs.py','motion_boundary_inputs.py','motion_temporal_features.py','temporal_boundary_inputs.py',
           'temporal_boundary_banks.py','test_temporal_boundary_banks.py','MOTION_BOUNDARY_INPUT_PROTOCOL.md',
           'MOTION_TEMPORAL_ADAPTER_PROTOCOL.md','motion_boundary_features.py','temporal_bin_features.py',
           'segment_template_energy.py','verify_temporal_bin_cache.py','query_score_archive.py']
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},inputs=archive.protocol['inputs'],fold_by_video=inputs.folds,
        input_receipt=inputs.receipt,numerical_threads=2,
        scope='Preparation only:exact event/background membership,arbitrary-time descriptors and distances;no detector settings/predictions/F1.',paid_calls=0)
    dump(out/'protocol.json',protocol)
    # Re-read source curve anchors separately,without using the archive's arrays.
    original={}
    with gzip.open(archive.folder/'calibration_curves.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);key=r['outer_fold'],r['video_id'];a=r['anchors']
            if key in original:assert original[key]==a
            else:original[key]=a
    assert len(original)==128
    bank_rows=[];reference_rows=[]
    for (fold,vid),a in sorted(archive.anchors.items()):
        np.testing.assert_array_equal(a,original[fold,vid])
        refs=[v for v in sorted(inputs.items) if inputs.folds[v]!=fold and inputs.groups[v]!=inputs.groups[vid]]
        assert refs==inputs.references[fold,vid]
        assert all(inputs.folds[v]!=fold and inputs.groups[v]!=inputs.groups[vid] for v in refs)
        reference_rows.append(dict(outer_fold=fold,query_video=vid,reference_videos=refs,query_group_excluded=True,query_fold_excluded=True))
        if inputs.folds[vid]==fold:
            assert (fold,vid) not in inputs.banks;continue
        expected=independent_bank(inputs.items[vid],original[fold,vid]);actual=inputs.banks[fold,vid]
        for name in ['positive_times','augmented_times','augmented_event_index','augmented_offsets']:
            np.testing.assert_array_equal(actual[name],expected[name])
        for mode in ['uniform','proposals']:np.testing.assert_array_equal(actual['negatives'][mode],expected['negatives'][mode])
        assert actual['proposal_uniform_fallback']==expected['proposal_uniform_fallback'] and actual['dropped_augmented_centers']==expected['dropped_augmented_centers']
        bank_rows.append(dict(outer_fold=fold,video_id=vid,**expected))
    assert len(bank_rows)==96 and len(reference_rows)==128
    dump(out/'case_banks.json',bank_rows);dump(out/'reference_pools.json',reference_rows)
    tables=[];coordinates=0;maximum=0.;normalizers=0
    with threadpool_limits(limits=2):
        for vid in sorted(inputs.items):
            record=inputs.receipt['native_records'][vid]
            with np.load(ROOT/record['source']) as raw:
                times=raw['times'].astype(float);edges=np.r_[times,inputs.items[vid]['duration_s']];weights=np.diff(edges);operators={}
                motion=raw['motion'].astype(float);n=len(times)
                native_views=dict(hof=motion[:,:,:9].reshape(n,144),mbh=motion[:,:,9:].reshape(n,256),joint=motion.reshape(n,400))
                for view in inputs.views:
                    kind,descriptor_mode=view_spec(view);x=native_views[kind];mu=np.average(x,axis=0,weights=weights)
                    var=float(np.average(np.einsum('ij,ij->i',x-mu,x-mu),weights=weights));scale=np.sqrt(var) if var>1e-12 else 1.
                    m=inputs.moments[vid,view];np.testing.assert_allclose(m.center,mu,atol=1e-12,rtol=0);np.testing.assert_allclose(m.scale,scale,atol=1e-12,rtol=0)
                    x=(x-mu)/scale
                    if descriptor_mode=='contrast':normalizers+=1
                    for fold in range(4):
                        for window in inputs.windows:
                            cases=[('query',archive.anchors[fold,vid],inputs.query_features(fold,vid,view,window))]
                            if (fold,vid) in inputs.banks:
                                b=inputs.bank_features(fold,vid,view,window);cases.append(('bank',b['times'],b['values']))
                                bank=inputs.banks[fold,vid]
                                np.testing.assert_array_equal(b['times'][b['positive_indices']],bank['positive_times'])
                                np.testing.assert_array_equal(b['times'][b['augmented_indices']],bank['augmented_times'])
                                for mode in bank['negatives']:np.testing.assert_array_equal(b['times'][b['negative_indices'][mode]],bank['negatives'][mode])
                            for role,centers,actual in cases:
                                key=fold,window,role
                                if key not in operators:operators[key]=overlap_weights(edges,centers,window)
                                means=(operators[key]@x).reshape(len(centers),3,x.shape[1])
                                independent=((means-means.mean(axis=1,keepdims=True))/np.sqrt(3)).reshape(actual.shape) if descriptor_mode=='contrast' else (means/np.sqrt(3)).reshape(actual.shape)
                                error=float(np.max(abs(actual-independent)));np.testing.assert_allclose(actual,independent,atol=1e-9,rtol=0)
                                maximum=max(maximum,error);coordinates+=actual.size
                                tables.append(dict(fold=fold,video_id=vid,view=view,half_width_s=window,role=role,rows=len(centers),dimensions=actual.shape[1],
                                    centers_sha256=digest(centers),values_sha256=digest(actual),maximum_independent_error=error))
            print(json.dumps(dict(event='motion_boundary_input_video',video_id=vid,descriptor_tables=len(tables),maximum_error=maximum)),flush=True)
        assert len(tables)==4032 and sum(r['role']=='query' for r in tables)==2304 and normalizers==96
        lookup={(r['fold'],r['video_id'],r['view'],r['half_width_s'],r['role']):r for r in tables}
        distance_rows=[];maximum_distance=0.
        for fold in range(4):
            query=min(inputs.items,key=lambda v:(len(archive.anchors[fold,v]),v))
            for view in inputs.views:
                for window in inputs.windows:
                    full=inputs.query_features(fold,query,view,window);qidx=np.linspace(0,len(full)-1,min(5,len(full)),dtype=int);q=full[qidx]
                    vectors={name:[] for name in ['exact','augmented','uniform','proposals']};ids=[];count=0
                    for ref,bank in inputs.pool_banks(fold,query):
                        f=inputs.bank_features(fold,ref,view,window)
                        assert digest(f['values'])==lookup[fold,ref,view,window,'bank']['values_sha256']
                        vectors['exact'].append(f['values'][f['positive_indices']]);vectors['augmented'].append(f['values'][f['augmented_indices']])
                        ids.extend((f['augmented_event_index']+count).tolist());count+=len(bank['positive_times'])
                        for mode in ['uniform','proposals']:vectors[mode].append(f['values'][f['negative_indices'][mode]])
                    for mode,chunks in vectors.items():
                        templates=np.concatenate(chunks);assert len(templates)>0
                        events=np.asarray(ids,int) if mode=='augmented' else np.arange(len(templates))
                        n=count if mode=='augmented' else len(templates)
                        actual=event_squared_distances(q,templates,events,n)
                        raw=cdist(q,templates,metric='sqeuclidean')
                        expected=np.column_stack([raw[:,events==i].min(axis=1) for i in range(n)]) if mode=='augmented' else raw
                        if mode=='exact':assert n==count
                        error=float(np.max(abs(actual-expected)));np.testing.assert_allclose(actual,expected,atol=1e-9,rtol=0)
                        np.testing.assert_allclose(nearest_mean(actual,3),np.sort(expected,axis=1)[:,:min(3,n)].mean(axis=1),atol=1e-9,rtol=0)
                        maximum_distance=max(maximum_distance,error)
                        distance_rows.append(dict(fold=fold,query_video=query,view=view,half_width_s=window,mode=mode,queries=len(q),
                            query_indices=qidx.tolist(),query_times_s=archive.anchors[fold,query][qidx].tolist(),
                            template_samples=len(templates),canonical_events=n,maximum_direct_distance_error=error))
    assert len(distance_rows)==288 and all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    assert inputs.inputs_unchanged()
    assert all(sha(ROOT/i['label'])==i['label_sha256'] and sha(ROOT/i['video'])==i['video_sha256'] for i in inputs.items.values())
    dump(out/'descriptor_checks.json',tables);dump(out/'distance_checks.json',distance_rows)
    dump(out/'receipt.json',dict(status='passed_preparation_only',execution_code_commit=protocol['execution_code_commit'],
        source_hashes=protocol['source_hashes'],protocol_sha256=sha(out/'protocol.json'),
        outputs={n:sha(out/n) for n in ['case_banks.json','reference_pools.json','descriptor_checks.json','distance_checks.json']},
        outer_training_banks=96,reference_pools=128,independent_normalizers=96,query_descriptor_tables=2304,training_bank_descriptor_tables=1728,
        descriptor_coordinates_independently_checked=coordinates,maximum_descriptor_error=maximum,independent_distance_panels=288,
        maximum_direct_distance_error=maximum_distance,original_training_events=sum(len(r['positive_times']) for r in bank_rows),
        augmented_samples=sum(len(r['augmented_times']) for r in bank_rows),dropped_augmented_centers=sum(r['dropped_augmented_centers'] for r in bank_rows),
        proposal_uniform_fallback_banks=sum(r['proposal_uniform_fallback'] for r in bank_rows),
        detector_metrics_computed=False,paid_calls=0,new_encoder_forwards=0,new_trainable_heads=0,
        scope='All memberships/pools and arbitrary-time query/training descriptor coordinates independently audited. Distinct-event distance panels sampled5queries perfold/view/window with every permitted reference;no detector grid,F1 or heldout GT templates.'))


if __name__=='__main__':main()
