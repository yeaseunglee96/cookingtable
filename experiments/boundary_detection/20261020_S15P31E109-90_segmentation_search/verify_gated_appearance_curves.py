"""Direct SciPy distances and separate canonical-event grouping for saved W59 gated-appearance cues."""
import argparse
import gzip
import itertools
import json
from pathlib import Path
import numpy as np
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits
from search import HERE,sha,dump
from query_score_archive import QueryScoreArchive
from gated_appearance_inputs import GatedAppearanceInputs


def main(run):
    folder=HERE/'runs'/run;target=folder/'gated_appearance_curve_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config']
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    archive=QueryScoreArchive(cfg['score_archive_run']);inputs=GatedAppearanceInputs(archive)
    assert inputs.receipt==protocol['content_features']['gated_inputs']
    prep=HERE/'diagnostics'/cfg['preparation']
    guard=json.loads((prep/'preparation_publication_validation.json').read_text())
    assert guard['status']=='passed_preparation_only' and guard['input_receipt']==inputs.receipt
    assert all(sha(prep/n)==h for n,h in guard['hashes'].items())
    banks={(r['outer_fold'],r['video_id']):r for r in json.loads((prep/'case_banks.json').read_text())}
    pools={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in json.loads((prep/'reference_pools.json').read_text())}
    checked={(r['fold'],r['video_id'],r['view'],r['half_width_s'],r['role']):r for r in json.loads((prep/'descriptor_checks.json').read_text())}
    records={}
    with gzip.open(folder/'gated_appearance_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['outer_fold'],r['video_id'],r['view'],r['half_width_s']
            assert key not in records;records[key]=r
    assert set(records)==set(itertools.product(range(4),sorted(inputs.items),cfg['views'],cfg['half_widths_s']))
    full=training_full=sampled=full_rows=training_rows=mean_arrays=score_arrays=0;mean_error=score_error=0.
    with threadpool_limits(limits=2):
        for fold,view,window in itertools.product(range(4),cfg['views'],cfg['half_widths_s']):
            reference={}
            for f,vid in sorted(banks):
                if f!=fold:continue
                bank=banks[f,vid]
                reference[vid]={mode:inputs.features(vid,view,window,times) for mode,times in
                    [('exact',bank['positive_times']),('augmented',bank['augmented_times']),
                     ('uniform',bank['negatives']['uniform']),('proposals',bank['negatives']['proposals'])]}
            train=min((v for v in inputs.items if inputs.folds[v]!=fold),key=lambda v:(len(archive.anchors[fold,v]),v))
            for vid in sorted(inputs.items):
                row=records[fold,vid,view,window];anchors=archive.anchors[fold,vid];refs=pools[fold,vid]
                assert row['reference_videos']==refs
                assert row['reference_descriptor_hashes']=={r:checked[fold,r,view,window,'bank']['values_sha256'] for r in refs}
                assert row['query_descriptor_sha256']==checked[fold,vid,view,window,'query']['values_sha256']
                import hashlib
                assert row['anchors_sha256']==hashlib.sha256(np.asarray(anchors,dtype='<f8').tobytes()).hexdigest()
                assert row['reference_events']==sum(len(banks[fold,r]['positive_times']) for r in refs)
                assert row['augmented_samples']==sum(len(banks[fold,r]['augmented_times']) for r in refs)
                assert row['negative_samples']=={m:sum(len(banks[fold,r]['negatives'][m]) for r in refs) for m in cfg['negative_modes']}
                for name in ['p_exact','p_augmented','n_uniform','n_proposals']:
                    saved=np.asarray(row[name]);assert saved.shape==anchors.shape and np.isfinite(saved).all() and np.all(saved>=0)
                for pm,nm in itertools.product(cfg['positive_modes'],cfg['negative_modes']):
                    saved=np.asarray(row['scores'][pm+'/'+nm]);assert saved.shape==anchors.shape and np.isfinite(saved).all() and np.all((saved>=0)&(saved<=1))
                    total=np.asarray(row['p_'+pm])+np.asarray(row['n_'+nm])
                    assert row['neutral_counts'][pm+'/'+nm]==int(np.count_nonzero(total<=1e-12))
                heldout=inputs.folds[vid]==fold
                ids=np.arange(len(anchors)) if heldout or vid==train else np.asarray(sorted(set([0,len(anchors)//2,len(anchors)-1])))
                q=inputs.features(vid,view,window,anchors[ids]);means={}
                eventids=[];offset=0
                for ref in refs:
                    bank=banks[fold,ref];eventids.extend((np.asarray(bank['augmented_event_index'],int)+offset).tolist());offset+=len(bank['positive_times'])
                eventids=np.asarray(eventids,int)
                for mode in ['exact','augmented','uniform','proposals']:
                    values=np.concatenate([reference[r][mode] for r in refs]);distances=cdist(q,values,metric='sqeuclidean')
                    if mode=='augmented':distances=np.column_stack([distances[:,eventids==i].min(axis=1) for i in range(offset)])
                    expected=np.sort(distances,axis=1)[:,:min(3,distances.shape[1])].mean(axis=1)
                    name=('p_' if mode in ['exact','augmented'] else 'n_')+mode;means[name]=expected
                    error=float(np.max(abs(np.asarray(row[name])[ids]-expected)));mean_error=max(mean_error,error)
                    np.testing.assert_allclose(np.asarray(row[name])[ids],expected,atol=1e-9,rtol=0);mean_arrays+=1
                for pm,nm in itertools.product(cfg['positive_modes'],cfg['negative_modes']):
                    expected=np.asarray([b/(a+b) if a+b>1e-12 else .5 for a,b in zip(means['p_'+pm],means['n_'+nm])])
                    actual=np.asarray(row['scores'][pm+'/'+nm])[ids];error=float(np.max(abs(actual-expected)));score_error=max(score_error,error)
                    np.testing.assert_allclose(actual,expected,atol=2e-7,rtol=0);score_arrays+=1
                if heldout:full+=1;full_rows+=len(ids)
                elif vid==train:training_full+=1;training_rows+=len(ids)
                else:sampled+=1;training_rows+=len(ids)
            print(json.dumps(dict(event='independent_gated_appearance_profile',fold=fold,view=view,half_width_s=window)),flush=True)
    assert len(records)==3072 and full==768 and training_full==96 and sampled==2208 and mean_arrays==score_arrays==12288
    names=['verify_gated_appearance_curves.py', 'gated_appearance_inputs.py', 'gated_appearance_temporal.py', 'motion_temporal_features.py', 'motion_boundary_features.py', 'temporal_boundary_inputs.py', 'temporal_boundary_banks.py', 'temporal_bin_features.py', 'segment_template_energy.py', 'query_score_archive.py', 'search.py', 'GATED_APPEARANCE_INPUT_PROTOCOL.md']
    proof=dict(status='passed',curves_checked=len(records),heldout_curves_fully_recomputed=full,
        heldout_candidate_rows_recomputed=full_rows,training_curves_fully_recomputed=training_full,
        training_curves_sampled=sampled,training_candidate_rows_recomputed=training_rows,
        mean_arrays_checked=mean_arrays,score_arrays_checked=score_arrays,maximum_mean_error=mean_error,maximum_score_error=score_error,
        input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','gated_appearance_curves.jsonl.gz']},
        source_hashes={n:sha(HERE/n) for n in names},preparation_publication_sha256=sha(prep/'preparation_publication_validation.json'),
        scope='Published independently audited descriptors;separate direct SciPy distances,event-group minima,sort nearest3,and scalar ratios. All heldout candidates,one minimum-anchor training query per fold/all24profiles fully recomputed;other training curves sampled first/middle/last. All curve metadata checked. Not independent generalization.',paid_calls=0)
    dump(target,proof);print(json.dumps(proof),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
