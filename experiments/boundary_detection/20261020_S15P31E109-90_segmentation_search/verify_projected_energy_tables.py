"""W56: all heldout projected costs independently rebuilt; training tables sampled."""
import argparse
import gzip
import hashlib
import itertools
import json
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, sha, dump
from query_score_archive import QueryScoreArchive
from projected_path_model import ProjectedPaths
from independent_segment_costs import costs
from verify_segment_energy_tables import independent_templates


def main(run):
    folder=HERE/'runs'/run; target=folder/'interval_energy_validation.json'; cache_folder=folder/'iec'
    assert not target.exists() and not cache_folder.exists(); cache_folder.mkdir()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config']
    validation=json.loads((folder/'validation.json').read_text())
    assert validation['status']=='passed' and validation['conditions']==28288 and validation['interval_energy_tables']==1536
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    archive=QueryScoreArchive(cfg['score_archive_run']);model=ProjectedPaths(archive,cfg);inputs=model.inputs
    assert model.receipt==protocol['content_features'] and archive.receipt==protocol['score_archive']
    families=[v+'/'+k for v,k in itertools.product(cfg['views'],cfg['interval_kinds'])]
    expected_keys=set(itertools.product(range(4),sorted(inputs.items),families));saved={}
    with gzip.open(folder/'segment_energy_tables.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);key=row['outer_fold'],row['video_id'],row['energy_family'];assert key not in saved
            n=len(archive.anchors[key[:2]])+2;assert row['intervals']==n*(n-1)//2
            assert 0<=row['minimum']<=row['maximum'] and len(row['upper_sha256'])==64;saved[key]=row
    assert set(saved)==expected_keys
    independent={v:independent_templates(m,cfg) for v,m in model.views.items()}
    for view,banks in independent.items():
        for key,(_,halves,_) in banks.items():
            np.testing.assert_allclose(halves,model.ordered[view][key],atol=2e-11,rtol=0)
    cache_manifest=[];sample_rows=[];full_tables=sampled_tables=full_values=0;maximum=0.
    training_queries={(f,min(v for v in inputs.items if inputs.folds[v]!=f)) for f in range(4)}
    with threadpool_limits(limits=2):
        for fold,vid in sorted(archive.anchors):
            refs=sorted(v for v in inputs.items if inputs.folds[v]!=fold and inputs.groups[v]!=inputs.groups[vid])
            assert all(refs==m.references[fold,vid] for m in model.views.values())
            count=sum(len(independent[cfg['views'][0]][fold,r][2]) for r in refs)
            for family in families:
                assert saved[fold,vid,family]['reference_templates']==(count if family.split('/')[1].startswith('reference_') else 0)
            held=inputs.folds[vid]==fold
            if not held and (fold,vid) not in training_queries:continue
            cache={}
            for view in cfg['views']:
                bank=independent[view]
                halves=np.concatenate([bank[fold,r][1] for r in refs]);duration=np.concatenate([bank[fold,r][2] for r in refs])
                for kind in cfg['interval_kinds']:
                    family=view+'/'+kind;actual,digest=model.energy(fold,vid,family)
                    assert digest==saved[fold,vid,family]['upper_sha256']
                    edges=model.edges.copy();upper=np.triu_indices(len(edges),1)
                    pairs=[(0,len(edges)-1),(0,len(edges)//2),(1,2)]
                    c=None if kind.startswith('query_') else halves;d=None if c is None else duration
                    expected=costs(model.views[view].moments[vid],edges,kind,c,d,None if held else pairs)
                    if held:
                        error=float(np.max(abs(actual[upper]-expected[upper])))
                        np.testing.assert_allclose(actual[upper],expected[upper],atol=2e-9,rtol=0)
                        cache[family]=expected;full_tables+=1;full_values+=len(upper[0])
                    else:
                        production=np.asarray([actual[i,j] for i,j in pairs]);error=float(np.max(abs(production-expected)))
                        np.testing.assert_allclose(production,expected,atol=2e-9,rtol=0)
                        sampled_tables+=1;sample_rows.append(dict(fold=fold,video_id=vid,energy_family=family,
                            production_table_sha256=digest,pairs=pairs,independent_costs=expected.tolist(),maximum_error=error))
                    maximum=max(maximum,error)
            if held:
                path=cache_folder/(vid+'.npz');np.savez_compressed(path,**cache)
                with np.load(path) as reread:
                    for name in cache:np.testing.assert_array_equal(reread[name],cache[name])
                cache_manifest.append(dict(fold=fold,video_id=vid,path=path.relative_to(folder).as_posix(),sha256=sha(path),
                    array_sha256={n:hashlib.sha256(a.astype('<f8').tobytes()).hexdigest() for n,a in cache.items()}))
            print(json.dumps(dict(event='independent_projected_interval_query',outer_fold=fold,video_id=vid,full_heldout=held)),flush=True)
    assert full_tables==384 and sampled_tables==48 and len(cache_manifest)==32 and len(sample_rows)==48
    dump(folder/'independent_energy_cache_manifest.json',cache_manifest);dump(folder/'training_energy_samples.json',sample_rows)
    names=['verify_projected_energy_tables.py','verify_segment_energy_tables.py','independent_segment_costs.py',
           'projected_path_model.py','projected_segment_inputs.py','segment_template_inputs.py','segment_template_energy.py','ordered_segment_energy.py']
    proof=dict(status='passed',tables_metadata_checked=1536,heldout_tables_fully_recomputed=384,
        heldout_interval_values_recomputed=full_values,training_tables_exact_production_replay=48,
        training_tables_independently_sampled=48,training_interval_samples=144,maximum_numeric_error=maximum,
        independent_training_case_banks=288,
        input_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','segment_energy_tables.jsonl.gz']},
        source_hashes={n:sha(HERE/n) for n in names},manifest_sha256=sha(folder/'independent_energy_cache_manifest.json'),
        training_samples_sha256=sha(folder/'training_energy_samples.json'),paid_calls=0,
        scope='All384heldout tables fully independently recomputed with variance-plus-direct-cdist residuals;original production digests replayed.48training tables replay original hashes and have144independent pair samples;remaining1104training tables receive metadata/reference checks only. All288whole/ordered training banks rebuilt by overlaps. Local NPZ cache is regenerable,not a published opaque artifact.')
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['input_hashes','source_hashes','scope']}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run');main(p.parse_args().run)
