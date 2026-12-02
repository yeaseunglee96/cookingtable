"""Recompute all heldout costs by independent residual decomposition;sample training."""
import argparse
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from segment_path_model import SegmentPaths
from independent_segment_costs import costs


def independent_templates(inputs,cfg):
    result={}
    for (fold,vid),production in inputs.banks.items():
        assert inputs.folds[vid]!=fold;m=inputs.moments[vid];whole=[];halves=[];duration=[]
        for segment in inputs.items[vid]['segments']:
            start,end=segment['start_s'],segment['end_s'];assert start>=-.001 and end<=m.duration+.001
            a=max(0,start);b=min(m.duration,end);mid=(a+b)/2
            def mean(left,right):
                w=np.maximum(0,np.minimum(right,m.edges[1:])-np.maximum(left,m.edges[:-1]))
                return np.sum(w[:,None]*m.values,axis=0)/(right-left)
            whole.append(mean(a,b));halves.append([mean(a,mid),mean(mid,b)]);duration.append(end-start)
        whole=np.asarray(whole);halves=np.asarray(halves);duration=np.asarray(duration)
        np.testing.assert_allclose(whole,production['centroids'],atol=2e-11,rtol=0);np.testing.assert_array_equal(duration,production['durations'])
        result[fold,vid]=whole,halves,duration
    assert len(result)==96
    return result


def main(run):
    folder=HERE/'runs'/run;target=folder/'interval_energy_validation.json';cache_folder=folder/'iec'
    assert not target.exists() and not cache_folder.exists();cache_folder.mkdir()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];validation=json.loads((folder/'validation.json').read_text())
    assert validation['status']=='passed' and validation['conditions']==19072 and validation['interval_energy_tables']==1024
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    archive=QueryScoreArchive(cfg['score_archive_run']);model=SegmentPaths(archive,cfg);inputs=model.inputs
    assert model.receipt==protocol['content_features'] and archive.receipt==protocol['score_archive']
    expected_keys=set(itertools.product(range(4),sorted(inputs.items),cfg['energy_families']));saved={}
    with gzip.open(folder/'segment_energy_tables.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);key=row['outer_fold'],row['video_id'],row['energy_family'];assert key not in saved
            anchors=archive.anchors[key[:2]];n=len(anchors)+2;assert row['intervals']==n*(n-1)//2
            assert 0<=row['minimum']<=row['maximum'] and len(row['upper_sha256'])==64;saved[key]=row
    assert set(saved)==expected_keys
    independent=independent_templates(inputs,cfg);cache_manifest=[];sample_rows=[];full_tables=sampled_tables=full_values=0;maximum=0.
    training_queries={(f,min(v for v in inputs.items if inputs.folds[v]!=f)) for f in range(4)}
    with threadpool_limits(limits=2):
        for fold,vid in sorted(archive.anchors):
            refs=sorted(v for v in inputs.items if inputs.folds[v]!=fold and inputs.groups[v]!=inputs.groups[vid]);assert refs==inputs.references[fold,vid]
            count=sum(len(independent[fold,r][2]) for r in refs)
            for family in cfg['energy_families']:assert saved[fold,vid,family]['reference_templates']==(count if family.startswith('reference_') else 0)
            held=inputs.folds[vid]==fold
            if not held and (fold,vid) not in training_queries:continue
            whole=np.concatenate([independent[fold,r][0] for r in refs]);halves=np.concatenate([independent[fold,r][1] for r in refs]);duration=np.concatenate([independent[fold,r][2] for r in refs]);cache={}
            for family in cfg['energy_families']:
                actual,digest=model.energy(fold,vid,family);assert digest==saved[fold,vid,family]['upper_sha256']
                edges=model.edges.copy();upper=np.triu_indices(len(edges),1);pairs=[(0,len(edges)-1),(0,len(edges)//2),(1,2)]
                c=None if family.startswith('query_') else halves if 'halves' in family else whole;d=None if c is None else duration
                expected=costs(inputs.moments[vid],edges,family,c,d,None if held else pairs)
                if held:
                    error=float(np.max(abs(actual[upper]-expected[upper])));np.testing.assert_allclose(actual[upper],expected[upper],atol=2e-9,rtol=0)
                    cache[family]=expected;full_tables+=1;full_values+=len(upper[0])
                else:
                    production=np.asarray([actual[i,j] for i,j in pairs]);error=float(np.max(abs(production-expected)));np.testing.assert_allclose(production,expected,atol=2e-9,rtol=0)
                    sampled_tables+=1;sample_rows.append(dict(fold=fold,video_id=vid,energy_family=family,production_table_sha256=digest,pairs=pairs,independent_costs=expected.tolist(),maximum_error=error))
                maximum=max(maximum,error)
            if held:
                path=cache_folder/(vid+'.npz');np.savez_compressed(path,**cache)
                with np.load(path) as reread:
                    for name in cache:np.testing.assert_array_equal(reread[name],cache[name])
                cache_manifest.append(dict(fold=fold,video_id=vid,path=path.relative_to(folder).as_posix(),sha256=sha(path),array_sha256={n:hashlib.sha256(a.astype('<f8').tobytes()).hexdigest() for n,a in cache.items()}))
            print(json.dumps(dict(event='independent_interval_query',outer_fold=fold,video_id=vid,full_heldout=held)),flush=True)
    assert full_tables==256 and sampled_tables==32 and len(cache_manifest)==32 and len(sample_rows)==32
    dump(folder/'independent_energy_cache_manifest.json',cache_manifest);dump(folder/'training_energy_samples.json',sample_rows)
    names=['verify_segment_energy_tables.py','independent_segment_costs.py','segment_path_model.py','segment_template_inputs.py','segment_template_energy.py','ordered_segment_energy.py']
    proof=dict(status='passed',tables_metadata_checked=1024,heldout_tables_fully_recomputed=256,heldout_interval_values_recomputed=full_values,training_tables_exact_production_replay=32,training_tables_independently_sampled=32,training_interval_samples=96,maximum_numeric_error=maximum,independent_training_case_banks=96,
        input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','segment_energy_tables.jsonl.gz']},source_hashes={n:sha(HERE/n) for n in names},manifest_sha256=sha(folder/'independent_energy_cache_manifest.json'),training_samples_sha256=sha(folder/'training_energy_samples.json'),
        scope='All256heldout tables fully independently recomputed with variance-plus-direct-cdist residuals;production digests match saved original tables.32training tables replay original hashes and have96independent scalar-pair checks;remaining736training tables receive metadata/reference checks,not full numeric recomputation. Local NPZ cache is regenerable and not published as an opaque artifact.',paid_calls=0)
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['input_hashes','source_hashes','scope']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
