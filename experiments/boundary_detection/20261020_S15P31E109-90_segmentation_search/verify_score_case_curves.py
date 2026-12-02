"""Independent descriptor/case reconstruction and direct broadcast-distance audit."""
import argparse
import gzip
import itertools
import json
from pathlib import Path
import numpy as np
from search import HERE,sha,dump
from query_score_archive import QueryScoreArchive
from score_case_inputs import ScoreCaseInputs
from probe_score_cases import independent_descriptor,independent_bank


def direct_class(query,examples,groups,balanced):
    results=[]
    for start in range(0,len(query),16):
        distance=np.sum((query[start:start+16,None,:]-examples[None,:,:])**2,axis=2)
        if balanced:distance=np.column_stack([np.min(distance[:,groups==g],axis=1) for g in sorted(set(groups.tolist()))])
        results.extend(np.sort(distance,axis=1)[:,:min(3,distance.shape[1])].mean(axis=1))
    return np.asarray(results)


def main(run):
    folder=HERE/'runs'/run;target=folder/'score_case_curve_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];archive=QueryScoreArchive(cfg['score_archive_run']);model=ScoreCaseInputs(archive,cfg)
    assert json.loads(json.dumps(model.receipt))==protocol['content_features']['case_inputs']
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    features={};banks={}
    for (f,vid,view),actual in model.features.items():
        times,native=model.native[f,vid]
        features[f,vid,view]=independent_descriptor(archive.anchors[f,vid],model.base[f,vid],times,native,view.startswith('context'),view.endswith('center'))[0]
        np.testing.assert_allclose(features[f,vid,view],actual,atol=2e-12,rtol=0)
    for (f,vid),actual in model.banks.items():
        banks[f,vid]=independent_bank(archive.anchors[f,vid],[r['time_s'] for r in model.items[vid]['boundaries']],cfg)
        assert model.folds[vid]!=f
        for k in actual:np.testing.assert_array_equal(actual[k],banks[f,vid][k])
    seen=set();full_rows=sample_rows=0;full_arrays=0;maximum_error=0.
    with gzip.open(folder/'score_case_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);f,vid,view,aggregation=row['outer_fold'],row['video_id'],row['feature_view'],row['aggregation'];key=f,vid,view,aggregation
            assert key not in seen;seen.add(key);q=features[f,vid,view]
            refs=sorted(r for r in model.items if model.folds[r]!=f and model.groups[r]!=model.groups[vid])
            positive=[];negative=[];pg=[];ng=[]
            for ref in refs:
                b=banks[f,ref];x=features[f,ref,view]
                if b['positive']:positive.append(x[b['positive']]);pg.extend([model.groups[ref]]*len(b['positive']))
                if b['negative']:negative.append(x[b['negative']]);ng.extend([model.groups[ref]]*len(b['negative']))
            assert positive and negative
            ids=np.arange(len(q)) if model.folds[vid]==f else np.asarray(sorted(set([0,len(q)//2,len(q)-1])))
            dp=direct_class(q[ids],np.concatenate(positive),np.asarray(pg),aggregation=='group_min');dn=direct_class(q[ids],np.concatenate(negative),np.asarray(ng),aggregation=='group_min')
            ratio=np.divide(dn,dp+dn,out=np.full(len(ids),.5),where=dp+dn>1e-12)
            for k,expected in [('positive_distance',dp),('negative_distance',dn),('scores',ratio),('neutral',dp+dn<=1e-12)]:
                saved=np.asarray(row[k]);assert saved.shape==(len(q),)
                if k=='neutral':np.testing.assert_array_equal(saved[ids],expected)
                else:
                    error=float(np.max(abs(saved[ids]-expected)));maximum_error=max(maximum_error,error)
                    np.testing.assert_allclose(saved[ids],expected,atol=2e-11,rtol=0)
            scores=np.asarray(row['scores']);assert np.isfinite(scores).all() and np.all((scores>=0)&(scores<=1))
            if model.folds[vid]==f:full_arrays+=1;full_rows+=len(ids)
            else:sample_rows+=len(ids)
    assert seen==set(itertools.product(range(4),sorted(model.items),cfg['feature_views'],cfg['aggregations']))
    assert len(seen)==1024 and full_arrays==256 and sample_rows==2304
    names=['verify_score_case_curves.py','probe_score_cases.py','score_case_inputs.py','score_case_features.py','score_case_neighbors.py']
    proof=dict(status='passed',curves_checked=1024,heldout_curves_fully_recomputed=full_arrays,heldout_candidate_rows_recomputed=full_rows,training_candidate_rows_sampled=sample_rows,descriptor_tables_rebuilt=512,training_case_banks_rebuilt=96,maximum_numeric_error=maximum_error,
        input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','score_case_curves.jsonl.gz']},source_hashes={n:sha(HERE/n) for n in names},
        scope='All512 descriptors and96training-only cases reconstructed independently;all heldout ratios use direct subtraction/group minima,training curves sampled first/middle/last. No recomputation of upstream W53 native features. No claims of unexposed confirmation.',paid_calls=0)
    dump(target,proof);print(json.dumps(proof),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
